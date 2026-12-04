"""Exercise YAML preview/confirmation through MCP and the real component."""

import uuid

import pytest

from ...utilities.assertions import MCPAssertions, safe_call_tool
from ...utilities.cleanup import CleanupSteps
from .test_yaml_config import READ_TOOL, TOOL_NAME
from .test_yaml_config import (
    mcp_client_with_yaml_config as mcp_client_with_yaml_config,
)
from .test_yaml_config import yaml_config_tools_enabled as yaml_config_tools_enabled

pytestmark = pytest.mark.requires_tools_entry


@pytest.mark.filesystem
async def test_preview_then_confirm(mcp_client_with_yaml_config):
    """MCP preserves an intervening edit until its fresh preview is confirmed."""
    client = mcp_client_with_yaml_config
    fname = f"themes/confirm_{uuid.uuid4().hex[:8]}.yaml"
    args = {
        "file": fname,
        "action": "add",
        "yaml_path": "Confirmation Probe",
        "content": "marker: original\n",
    }
    try:
        async with MCPAssertions(client) as mcp:
            preview = await mcp.call_tool_success(TOOL_NAME, args)
            assert preview["preview"] is True, preview
            assert preview["written"] is False, preview
            assert "+Confirmation Probe:" in preview["diff"], preview
            assert preview["confirm_token"], preview
            read = await safe_call_tool(client, READ_TOOL, {"path": fname})
            assert not read.get("success", False), read

            done = await mcp.call_tool_success(
                TOOL_NAME, {**args, "confirm_token": preview["confirm_token"]}
            )
            assert done["written"] is True, done

            args.update(action="replace", content="marker: requested\n")
            preview = await mcp.call_tool_success(TOOL_NAME, args)
            changed = "Confirmation Probe:\n  marker: intervening\n"
            await mcp.call_tool_success(
                "ha_write_file",
                {"path": fname, "content": changed, "overwrite": True},
            )
            stale = await mcp.call_tool_success(
                TOOL_NAME, {**args, "confirm_token": preview["confirm_token"]}
            )
            assert stale["preview"] is True, stale
            assert stale["written"] is False, stale
            assert stale["confirm_token_mismatch"] is True, stale
            assert stale["confirm_token"] != preview["confirm_token"]
            assert "intervening" in stale["diff"], stale
            read = await mcp.call_tool_success(READ_TOOL, {"path": fname})
            assert read["content"] == changed, read

            done = await mcp.call_tool_success(
                TOOL_NAME, {**args, "confirm_token": stale["confirm_token"]}
            )
            assert done["written"] is True, done
            assert done["config_check"] == "ok", done
            read = await mcp.call_tool_success(READ_TOOL, {"path": fname})
            assert "marker: requested" in read["content"], read
    finally:
        with CleanupSteps() as cleanup:
            with cleanup.step():
                await safe_call_tool(
                    client, "ha_delete_file", {"path": fname, "confirm": True}
                )
            with cleanup.step():
                async with MCPAssertions(client) as mcp:
                    await mcp.call_tool_success(
                        "ha_call_service",
                        {"domain": "frontend", "service": "reload_themes"},
                    )
