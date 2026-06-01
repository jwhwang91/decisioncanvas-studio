from app.schemas import AgentUsageEvent, PackageSummary, PackageTemplateSummary


def test_agent_usage_event_defaults() -> None:
    event = AgentUsageEvent(provider="openai", model="gpt-4o", agent="REVIEW_AGENT", stage="REVIEW")
    assert event.billable is False
    assert event.usage_source == "unavailable"
    assert event.total_tokens == 0
    assert event.id.startswith("usage_")


def test_package_summary_construction() -> None:
    pkg = PackageSummary(
        id="core_blocks",
        name="Core Workflow Blocks",
        version="0.1.0",
        description="Generic blocks",
        kind="core",
        templates=[PackageTemplateSummary(id="hello_agent_pipeline", name="Hello Agent Pipeline")],
    )
    assert pkg.enabled is True
    assert len(pkg.templates) == 1
    assert pkg.templates[0].domain == ""
