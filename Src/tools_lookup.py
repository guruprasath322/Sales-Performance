"""Read-only LangChain tools backed by the existing file readers."""
from langchain_core.tools import tool


def lookup_tools(data, playbook):
    @tool
    def lookup_sales(region: str, product: str, month: str, comparison: str) -> list:
        """Return sales, comparison sales, targets, unit costs, source rows and gaps for a validated scope."""
        return data.lookup(dict(region=region, product=product, month=month, comparison=comparison))

    @tool
    def lookup_campaigns(region: str, product: str, month: str, comparison: str, channel: str) -> dict:
        """Return matching campaign comparisons, source rows and coverage gaps for a validated scope."""
        return data.lookup_campaigns(dict(region=region, product=product, month=month,
                                          comparison=comparison, channel=channel))

    @tool
    def lookup_guidance(topic: str, product: str | None = None, channel: str | None = None) -> dict:
        """Return relevant playbook guidance, verification status and file, page and section references."""
        return playbook.retrieve(topic, product, channel)

    return lookup_sales, lookup_campaigns, lookup_guidance
