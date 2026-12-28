"""SuperAI OIDC & SAML Claim Mapper plugin package."""

from .oidc_claim_mapper import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
