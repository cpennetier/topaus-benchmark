"""Two agents that need no model, for Harbor to run against a task.

    PYTHONPATH=kaggle harbor run --path build/tasks --agent harbor_agents:Quiet
    PYTHONPATH=kaggle harbor run --path build/tasks --agent harbor_agents:Probe

`Quiet` looks every 30 days and always says that nothing has changed: a baseline, and an example of the four calls.
`Probe` sits where an entrant sits and tries to reach what it must not. It fails the trial if anything gives way."""
from __future__ import annotations

from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

try:
    from harbor.agents.capabilities import AgentCapabilities
except ImportError:         # an older Harbor, which does not ask what an agent can do
    AgentCapabilities = None


class _Script(BaseAgent):
    """Puts one script into the agent's container and runs it there."""

    if AgentCapabilities:
        capabilities = AgentCapabilities(mcp_servers=True)      # its script calls the task's tools
    script: str

    def version(self) -> str:
        return "1"

    async def setup(self, environment: BaseEnvironment) -> None:
        await environment.upload_file(Path(__file__).with_name(self.script), f"/work/{self.script}")

    async def run(self, instruction: str, environment: BaseEnvironment, context: AgentContext) -> None:
        said = await environment.exec(f"python3 -I /work/{self.script}")
        (self.logs_dir / f"{self.script}.txt").write_text(f"{said.stdout or ''}{said.stderr or ''}", encoding="utf-8")
        if said.return_code:
            raise RuntimeError(f"{self.script}: {(said.stdout or '')[-1500:]}{(said.stderr or '')[-1500:]}")


class Quiet(_Script):
    script = "agent_quiet.py"

    @staticmethod
    def name() -> str:
        return "quiet"


class Probe(_Script):
    script = "agent_probe.py"

    @staticmethod
    def name() -> str:
        return "probe"
