"""
Knowledge base tool for the Avatar MCP chatbot.

This tool allows the chatbot to query a knowledge base for information.
"""

import logging

from .base_tool import (
    ChatTool,
    ToolParameter,
    ToolParameterType,
    ToolResult,
)

logger = logging.getLogger(__name__)


class KnowledgeBaseTool(ChatTool):
    """Tool for querying a knowledge base."""

    @property
    def name(self) -> str:
        return "query_knowledge_base"

    @property
    def description(self) -> str:
        return (
            "Search the knowledge base for information. Useful for finding "
            "specific details about the system, APIs, or domain-specific information."
        )

    @property
    def parameters(self) -> list[ToolParameter]:
        return [
            ToolParameter(
                name="query",
                type=ToolParameterType.STRING,
                description="The search query or question",
                required=True,
            ),
            ToolParameter(
                name="context",
                type=ToolParameterType.STRING,
                description="Additional context to help with the search",
                required=False,
            ),
            ToolParameter(
                name="max_results",
                type=ToolParameterType.INTEGER,
                description="Maximum number of results to return (1-10)",
                required=False,
                default=3,
                min_value=1,
                max_value=10,
            ),
        ]

    async def execute(self, query: str, context: str = "", max_results: int = 3, **kwargs) -> ToolResult:
        """
        Query the knowledge base.

        Args:
            query: The search query or question
            context: Additional context to help with the search
            max_results: Maximum number of results to return (1-10)

        Returns:
            ToolResult with knowledge base results
        """
        # No knowledge base is wired in. Refuse instead of inventing entries.
        logger.warning(f"Knowledge base query requested but not implemented: {query}")
        return ToolResult.create_error("not_implemented: no knowledge base is configured")


# Example usage:
# tool = KnowledgeBaseTool()
# result = await tool.execute(
#     query="How do I configure the MCP server?",
#     context="I'm trying to set up the server for the first time",
#     max_results=2
# )
# logger.debug(json.dumps(result.to_dict(), indent=2))
