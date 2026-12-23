"""
Web search tool for the Avatar MCP chatbot.

This tool allows the chatbot to perform web searches to get up-to-date information.
"""

import logging

from .base_tool import (
    ChatTool,
    ToolParameter,
    ToolParameterType,
    ToolResult,
)

logger = logging.getLogger(__name__)


class WebSearchTool(ChatTool):
    """Tool for performing web searches."""

    @property
    def name(self) -> str:
        return "web_search"

    @property
    def description(self) -> str:
        return "Search the web for information. Useful for finding current information that the AI doesn't know."

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="query",
                type=ToolParameterType.STRING,
                description="The search query",
                required=True,
            ),
            ToolParameter(
                name="max_results",
                type=ToolParameterType.INTEGER,
                description="Maximum number of results to return (1-10)",
                required=False,
                default=5,
                min_value=1,
                max_value=10,
            ),
        ]

    async def execute(self, query: str, max_results: int = 5, **kwargs) -> ToolResult:
        """
        Execute a web search.

        Args:
            query: The search query
            max_results: Maximum number of results to return (1-10)

        Returns:
            ToolResult with search results
        """
        # No search backend is wired in. Refuse instead of inventing results.
        logger.warning(f"Web search requested but not implemented: {query}")
        return ToolResult.create_error("not_implemented: web search has no search backend configured")


# Example usage:
# tool = WebSearchTool()
# result = await tool.execute(query="latest Python features", max_results=3)
# logger.debug(json.dumps(result.to_dict(), indent=2))
