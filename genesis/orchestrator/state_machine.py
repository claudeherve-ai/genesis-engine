"""State machine for the Genesis Engine 5-stage pipeline lifecycle.

Manages transitions through ANALYZE → ARCHITECT → BUILD → TEST → DEPLOY
with a TEST→BUILD retry loop (max 3 retries, default threshold 0.80).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from genesis.llm.provider import LLMProvider
from genesis.adapters.base import DeploymentTarget, DeploymentResult
from genesis.models.build import Build, BuildStatus, PipelineStage
from genesis.models.agent import DomainModel, AgentArchitecture, AgentDefinition, TestScenario
from genesis.models.test_results import TestResults
from genesis.pipeline.analyze import AnalyzeStage
from genesis.pipeline.architect import ArchitectStage
from genesis.pipeline.build import BuildStage as BuildPipelineStage
from genesis.pipeline.test import TestStage as TestPipelineStage
from genesis.runtime.sandbox import AgentRuntime
from genesis.pipeline.verify import verify_agents
from genesis.pipeline.deploy import DeployStage
from genesis.orchestrator.deploy_finalize import deployment_artifact
from genesis.storage.repository import ProjectRepository, BuildRepository

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_TEST_THRESHOLD = 0.80
MAX_BUILD_RETRIES = 3

# Ordered pipeline stages
_PIPELINE_SEQUENCE: List[PipelineStage] = [
    PipelineStage.ANALYZE,
    PipelineStage.ARCHITECT,
    PipelineStage.BUILD,
    PipelineStage.TEST,
    PipelineStage.DEPLOY,
]

# Map PipelineStage → BuildStatus (the "executing" status)
_STAGE_TO_STATUS: Dict[PipelineStage, BuildStatus] = {
    PipelineStage.ANALYZE: BuildStatus.ANALYZING,
    PipelineStage.ARCHITECT: BuildStatus.ARCHITECTING,
    PipelineStage.BUILD: BuildStatus.BUILDING,
    PipelineStage.TEST: BuildStatus.TESTING,
    PipelineStage.DEPLOY: BuildStatus.DEPLOYING,
}


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


class Orchestrator:
    """Manages the 5-stage pipeline lifecycle for a Build.

    Coordinates pipeline stages (ANALYZE → ARCHITECT → BUILD → TEST →
    DEPLOY), persists state to storage after each transition, and handles
    the TEST→BUILD retry loop when test quality is below threshold.

    Args:
        llm: An LLMProvider instance used by ANALYZE, ARCHITECT, BUILD, and
            TEST stages.
        project_repo: Repository for updating project records.
        build_repo: Repository for persisting build state.
        target: A DeploymentTarget adapter (AgentSystem, Hermes, etc.).
        test_threshold: Minimum overall_score for tests to pass (default 0.80).
        max_retries: Maximum TEST→BUILD retry loop iterations (default 3).
    """

    def __init__(
        self,
        llm: LLMProvider,
        project_repo: ProjectRepository,
        build_repo: BuildRepository,
        target: DeploymentTarget,
        test_threshold: float = DEFAULT_TEST_THRESHOLD,
        max_retries: int = MAX_BUILD_RETRIES,
    ) -> None:
        self.llm = llm
        self.project_repo = project_repo
        self.build_repo = build_repo
        self.target = target
        self.test_threshold = test_threshold
        self.max_retries = max_retries

        # Stage instances created lazily with injected dependencies
        self._analyze_stage = AnalyzeStage(llm)
        self._architect_stage = ArchitectStage(llm)
        self._build_stage = BuildPipelineStage(llm)
        self._runtime = AgentRuntime(llm)
        self._test_stage = TestPipelineStage(llm, runtime=self._runtime)
        self._deploy_stage = DeployStage(target)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run_pipeline(self, build: Build) -> Build:
        """Execute the full 5-stage pipeline for a build.

        Transitions the build through ANALYZE → ARCHITECT → BUILD → TEST →
        DEPLOY, with a TEST→BUILD retry loop when test score is below
        threshold. Updates storage after each stage. Catches exceptions
        and marks the build as FAILED on error.

        Args:
            build: The Build to execute. Must have status=QUEUED or be
                pre-initialised. The instance is mutated in-place and also
                returned.

        Returns:
            The completed (or failed) Build instance.
        """
        retries = build.retries
        artifacts: Dict[str, Any] = build.artifacts or {}

        try:
            # --- Stage 1: ANALYZE ---
            domain_model = await self._run_analyze(build)
            artifacts["domain_model"] = domain_model.model_dump()

            # --- Stage 2: ARCHITECT ---
            architecture = await self._run_architect(build, domain_model)
            artifacts["architecture"] = architecture.model_dump()

            # --- Stages 3+4: BUILD ↔ TEST retry loop ---
            agents, test_results, verification, retries = (
                await self._run_build_test_loop(
                build, architecture, retries
            )
            )
            artifacts["agents"] = [a.model_dump() for a in agents]
            build.test_results = test_results.model_dump()
            build.retries = retries
            if test_results.transcripts:
                artifacts["test_transcripts"] = test_results.transcripts
            if not test_results.passed:
                raise RuntimeError(
                    "TEST quality gate failed after "
                    f"{retries} retries: score "
                    f"{test_results.overall_score:.2f} is below "
                    f"{self.test_threshold:.2f}"
                )

            # --- Verification: double-check agent quality ---
            if verification is None:
                raise RuntimeError("Verification did not produce a result")
            artifacts["verification"] = verification
            logger.info("Verification complete — score=%.2f", verification.get("score", 0))
            verification_score = float(verification.get("score", 0))
            if (
                verification.get("passed") is not True
                or verification_score < self.test_threshold
            ):
                raise RuntimeError(
                    "Verification quality gate failed after "
                    f"{retries} retries: passed="
                    f"{verification.get('passed')!r}, score="
                    f"{verification_score:.2f}, threshold="
                    f"{self.test_threshold:.2f}"
                )

            # --- Human-in-the-loop approval gate (optional) ---
            # When the target config opts in, pause exactly once before deploy.
            # Build status itself is the gate (no separate store): artifacts are
            # persisted so the agents can be reconstructed and deployed when the
            # build is approved out-of-band via the API.
            if (build.target_config or {}).get("require_approval"):
                build.artifacts = artifacts
                build.stage = PipelineStage.DEPLOY
                build.status = BuildStatus.AWAITING_APPROVAL
                build.stage_progress = 0.8
                await self._persist(build)
                logger.info("Pipeline paused for approval — build=%s", build.id)
                return build

            # --- Stage 5: DEPLOY ---
            deployment = await self._run_deploy(build, agents)
            artifacts["deployment"] = deployment_artifact(deployment)

            # --- Success ---
            build.artifacts = artifacts
            build.stage = PipelineStage.DEPLOY
            build.status = BuildStatus.COMPLETED
            build.stage_progress = 1.0
            build.completed_at = datetime.now(timezone.utc)
            await self._persist(build)
            logger.info("Pipeline complete — build=%s", build.id)

        except Exception as exc:
            logger.exception("Pipeline failed — build=%s: %s", build.id, exc)
            build.artifacts = artifacts or None
            build.status = BuildStatus.FAILED
            build.error = str(exc)
            build.retries = retries
            build.completed_at = datetime.now(timezone.utc)
            await self._persist(build)

        return build

    # ------------------------------------------------------------------
    # Stage runners (each transitions status, runs the stage, persists)
    # ------------------------------------------------------------------

    async def _run_analyze(self, build: Build) -> DomainModel:
        """Execute the ANALYZE stage."""
        self._transition(build, PipelineStage.ANALYZE, 0.0)
        await self._persist(build)

        domain_model = await self._analyze_stage.run(
            build.problem_description,
            feedback_seed=build.feedback_seed,
        )

        self._transition(build, PipelineStage.ANALYZE, 0.2)
        await self._persist(build)

        logger.info("ANALYZE complete — build=%s", build.id)
        return domain_model

    async def _run_architect(
        self, build: Build, domain_model: DomainModel
    ) -> AgentArchitecture:
        """Execute the ARCHITECT stage."""
        self._transition(build, PipelineStage.ARCHITECT, 0.2)
        await self._persist(build)

        architecture = await self._architect_stage.run(
            domain_model, build.problem_description
        )

        self._transition(build, PipelineStage.ARCHITECT, 0.4)
        await self._persist(build)

        logger.info("ARCHITECT complete — build=%s", build.id)
        return architecture

    async def _run_build_test_loop(
        self,
        build: Build,
        architecture: AgentArchitecture,
        retries: int,
    ) -> tuple[
        List[AgentDefinition],
        TestResults,
        Optional[Dict[str, Any]],
        int,
    ]:
        """Execute the BUILD → TEST → VERIFY cycle with retry loop.

        If TEST or verification is below threshold and retries remain, feeds
        the evidence back into BUILD and re-runs both gates.
        """
        feedback: Optional[Any] = None

        # Provide the TEST stage with concrete, executable scenarios so it runs
        # agents for real. Reset afterwards so the stage instance stays clean.
        scenarios = [
            TestScenario(**s) for s in architecture.test_scenarios
        ]
        if hasattr(self._test_stage, "set_scenarios"):
            self._test_stage.set_scenarios(scenarios)
        if hasattr(self._test_stage, "set_topology"):
            self._test_stage.set_topology(architecture.topology)

        try:
            while True:
                # -- BUILD --
                self._transition(build, PipelineStage.BUILD, 0.4)
                build.retries = retries
                await self._persist(build)

                agents = await self._build_stage.run(architecture, feedback=feedback)

                self._transition(build, PipelineStage.BUILD, 0.6)
                await self._persist(build)

                # -- TEST --
                self._transition(build, PipelineStage.TEST, 0.6)
                await self._persist(build)

                test_results = await self._test_stage.run(agents)

                # Check threshold via the model's own method (sets .passed)
                test_results.check_threshold(self.test_threshold)

                self._transition(build, PipelineStage.TEST, 0.8)
                await self._persist(build)

                logger.info(
                    "TEST complete — build=%s score=%.2f passed=%s retries=%d",
                    build.id,
                    test_results.overall_score,
                    test_results.passed,
                    retries,
                )

                if test_results.passed:
                    verification = await verify_agents(
                        self.llm,
                        [a.model_dump() for a in agents],
                        {"topology": architecture.topology},
                    )
                    verification_score = float(verification.get("score", 0))
                    verification_passed = (
                        verification.get("passed") is True
                        and verification_score >= self.test_threshold
                    )
                    if verification_passed:
                        return agents, test_results, verification, retries

                    if retries < self.max_retries:
                        retries += 1
                        feedback = {
                            "quality_gate": "verification",
                            "passed": verification.get("passed"),
                            "score": verification_score,
                            "threshold": self.test_threshold,
                            "issues": verification.get("issues", []),
                            "agent_feedback": verification.get("agents", []),
                        }
                        logger.warning(
                            "BUILD retry %d/%d from verification — "
                            "build=%s score=%.2f threshold=%.2f",
                            retries,
                            self.max_retries,
                            build.id,
                            verification_score,
                            self.test_threshold,
                        )
                        continue

                    logger.error(
                        "Verification retries exhausted — build=%s "
                        "passed=%s score=%.2f threshold=%.2f",
                        build.id,
                        verification.get("passed"),
                        verification_score,
                        self.test_threshold,
                    )
                    return agents, test_results, verification, retries

                # Not passed — can we retry?
                if retries < self.max_retries:
                    retries += 1
                    feedback = test_results
                    logger.warning(
                        "BUILD retry %d/%d — build=%s score=%.2f threshold=%.2f",
                        retries,
                        self.max_retries,
                        build.id,
                        test_results.overall_score,
                        self.test_threshold,
                    )
                    continue

                # Return the final result so the caller can persist the evidence
                # before enforcing the fail-closed quality gate.
                logger.error(
                    "BUILD retries exhausted — build=%s score=%.2f threshold=%.2f",
                    build.id,
                    test_results.overall_score,
                    self.test_threshold,
                )
                return agents, test_results, None, retries
        finally:
            if hasattr(self._test_stage, "set_scenarios"):
                self._test_stage.set_scenarios([])
            if hasattr(self._test_stage, "set_topology"):
                self._test_stage.set_topology("router")

    async def _run_deploy(
        self,
        build: Build,
        agents: List[AgentDefinition],
    ) -> DeploymentResult:
        """Execute the DEPLOY stage."""
        self._transition(build, PipelineStage.DEPLOY, 0.8)
        await self._persist(build)

        deployment = await self._deploy_stage.run(agents, build.target_config)

        self._transition(build, PipelineStage.DEPLOY, 1.0)
        await self._persist(build)

        logger.info("DEPLOY complete — build=%s", build.id)
        return deployment

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _transition(
        build: Build,
        stage: PipelineStage,
        progress: float,
    ) -> None:
        """Update the build's stage, status, and progress in-place."""
        build.stage = stage
        build.status = _STAGE_TO_STATUS[stage]
        build.stage_progress = progress
        try:
            from genesis.observability.cost import set_active_context

            set_active_context(stage=stage.value, build_id=build.id)
        except Exception:  # pragma: no cover - cost tracking is best-effort
            pass

    async def _persist(self, build: Build) -> None:
        """Persist the build's current state to storage."""
        try:
            await self.build_repo.update(build)
        except Exception as exc:
            logger.error(
                "Failed to persist build %s at stage %s: %s",
                build.id,
                build.stage,
                exc,
            )