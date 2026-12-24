import unittest

from backend.mcp_server import tools


class MCPRegistryTests(unittest.IsolatedAsyncioTestCase):

    async def test_required_tools_and_schemas(self):

        required = {
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order"
        }

        # Retrieve actual MCP tool definitions
        listed = await tools()

        names = [tool.name for tool in listed]

        # Prevent duplicate registrations
        self.assertEqual(
            len(names),
            len(set(names)),
            "Duplicate tool name"
        )

        # Verify all mandatory tools are present
        missing = required - set(names)

        self.assertFalse(
            missing,
            f"Missing mandatory tools: {missing}"
        )

        # Verify input and output schemas
        for tool in listed:

            if tool.name in required:

                with self.subTest(tool=tool.name):

                    self.assertEqual(
                        tool.inputSchema["type"],
                        "object"
                    )

                    self.assertTrue(tool.outputSchema)

                    self.assertEqual(
                        tool.outputSchema["type"],
                        "object"
                    )
