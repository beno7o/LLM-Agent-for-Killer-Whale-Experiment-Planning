"""MCP server (stdio) exposing the four read-only DCLDE tools.

Run: python -m dclde_agent.server      (normally started by the agent, or by any MCP client)
"""
from typing import Literal

from mcp.server.mcpserver import MCPServer
from mcp_types import ToolAnnotations

from dclde_agent import tools

server = MCPServer(
    "dclde-split-planner",
    instructions="Read-only facts about the DCLDE 2027 killer whale annotation dataset (32 deployments) and a "
                 "checker for deployment-held-out train/validation/test splits.",
)
READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)


@server.tool(annotations=READ_ONLY)
def deployment_summary(name: str | None = None) -> dict:
    """Without a name: a table of all 32 deployments (provider, region, sample rate, how completely killer
    whale calls were annotated, usable killer whale and non-killer-whale annotation counts, sound files).
    `name` = a deployment (e.g. 'HaroStraitNorth'): details of that deployment (location, depth, sample rate,
    usable bandwidth, recorder, dates, counts per class, excluded annotations, notes).
    `name` = a provider (code or full name, e.g. 'UAF_NGOS' or 'University of Alaska Fairbanks'), a region
    (e.g. 'Haro Strait') or a site: the table of its deployments."""
    return tools.deployment_summary(name)


@server.tool(annotations=READ_ONLY)
def class_counts(datasets: list[str] | None = None, by: Literal["class", "ecotype"] = "class",
                 include_uncertain: bool = False, include_file_level: bool = False) -> dict:
    """Annotation counts per deployment. by='class': KW (killer whale), HW (humpback), AB (abiotic), UndBio.
    by='ecotype': killer whale annotations per ecotype (SRKW, NRKW, TKW, SAR, OKW, no_ecotype).
    By default uncertain killer whale labels, file-level labels and zero-length annotations are not counted.
    Every result also gives the number of uncertain, file-level and zero-length annotations of the selected
    deployments and whether they were counted. Omit `datasets` for all deployments."""
    return tools.class_counts(datasets, by, include_uncertain, include_file_level)


@server.tool(annotations=READ_ONLY)
def annotation_notes(dataset: str) -> dict:
    """How one deployment was annotated according to the dataset paper: whether all killer whale calls were
    labelled, whether its unannotated audio may be used as negatives (background), the uncertain-label policy,
    detector pre-selection, ecotypes, related deployments that recorded the same encounters, and caveats."""
    return tools.annotation_notes(dataset)


@server.tool(annotations=READ_ONLY)
def check_split(train: list[str], test: list[str], validation: list[str] | None = None,
                background_from: list[str] | None = None,
                task: Literal["detection", "ecotype"] = "detection") -> dict:
    """Check a deployment-held-out experiment. Lists contain deployment names (or 'Deployment/soundfile').
    `background_from` = deployments whose unannotated audio is used as negatives (must also be in a split).
    Returns passed (true only if there are no errors), errors (leakage between sides, same encounter on both
    sides, background from weakly labelled deployments, test without positives or negatives, unseen ecotypes),
    warnings, and counts per side. Always run this before recommending a split."""
    return tools.check_split(train, test, validation, background_from, task)


def main() -> None:
    server.run("stdio")


if __name__ == "__main__":
    main()
