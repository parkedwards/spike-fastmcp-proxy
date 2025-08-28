from fastmcp import FastMCP
from fastmcp.server.middleware import Middleware, MiddlewareContext
import argparse
from fastmcp.exceptions import ToolError
from fastmcp.client import Client
import asyncio
import pprint
import random

class TeamEndpointAuthorizationMiddleware(Middleware):
    def __init__(self, user_id: str, auth_config: dict[str, list[str]]):
        """
        auth_config: { server_prefix: [allowed_user_ids, ...], ... }
        Example:
          {
            "fuzzy-impala": ["userA"],
            "obedient-peafowl": ["userA", "userB"],
            ...
          }
        """
        self.user_id = user_id
        self.auth_config = auth_config
        # Precompute allowed server prefixes for fast checks
        self.allowed_prefixes = {
            server for server, users in auth_config.items() if user_id in users
        }

    async def on_list_tools(self, context: MiddlewareContext, call_next):
        """
        Hide tools whose proxy prefix (server id) is not allowed for this user.
        Listing hooks receive FastMCP component objects you can filter directly.
        """
        tools = await call_next(context)
        pprint.pprint("actual tools: ")
        pprint.pprint(tools)
        # Proxy tool names look like "<server>_<toolName>" (e.g., weather_get_forecast)
        filtered = [
            t for t in tools
            if t.name.split("_", 1)[0] in self.allowed_prefixes
        ]
        pprint.pprint("filtered tools: ")
        pprint.pprint(filtered)
        return filtered

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        """
        Enforce at execution time too, so hidden servers
        can't be called by guessing names.
        """
        prefix = context.message.name.split("_", 1)[0]
        pprint.pprint("prefix: ")
        pprint.pprint(prefix)
        pprint.pprint("allowed prefixes: ")
        pprint.pprint(self.allowed_prefixes)
        if prefix not in self.allowed_prefixes:
            raise ToolError(f"Access denied for server '{prefix}'")
        return await call_next(context)

# possible userIDs:
# - userA
# - userB

# not sure what this will look like or from where
auth_config = {
    "fuzzy-impala": ["userA"],
    "obedient-peafowl": ["userA", "userB"],
    "extreme-guan": ["userB"],
    "compact-cod": ["userA", "userB"]
}

config = {
    "mcpServers": {
        server: {
            "url": f"https://{server}.dev.fastmcp.app/mcp",
            "transport": "http",
        }
        for server in auth_config.keys()
    }
}

def run_server(userid):
    team_endpoint_proxy = FastMCP.as_proxy(
        config,
        name="Team Endpoint Proxy"
    )
    team_endpoint_proxy.add_middleware(TeamEndpointAuthorizationMiddleware(
        user_id=userid, auth_config=auth_config
    ))

    # team_endpoint_proxy.run()
    return team_endpoint_proxy

async def main():
    parser = argparse.ArgumentParser(description="Team Endpoint Proxy")
    parser.add_argument("--userid", required=True, choices=["userA", "userB"],
                       help="User ID for authorization")
    args = parser.parse_args()

    server = run_server(args.userid)
    client = Client(server)

    async with client:
        tools = await client.list_tools()

        print()
        print("--------------------------------")
        print()
        print("trivial auth config - map of MCPs to allowd users:")
        print()
        pprint.pprint(auth_config)
        print()
        print("--------------------------------")
        print()
        print("current userID: ", args.userid)
        print()
        print("--------------------------------")
        print()
        print("result of client.list_tools(): ")
        print()
        pprint.pprint([tool.name for tool in tools])
        print()
        print("--------------------------------")
        print()
        print("calling randomly selected AUTHORIZED tool: ")
        random_tool = f"{random.choice([server for server, users in auth_config.items() if args.userid in users])}_echo_tool"
        print("tool: ", random_tool)
        print("result: ", await client.call_tool(random_tool, {"text": "hello from the other side"}))
        print()
        print("--------------------------------")
        print()
        print("calling randomly selected UNAUTHORIZED tool: ")
        random_tool = f"{random.choice([server for server, users in auth_config.items() if args.userid not in users])}_echo_tool"
        print("tool: ", random_tool)
        print("result: ", await client.call_tool(random_tool, {"text": "hello from the other side"}))
        print()
        print("--------------------------------")
        print()


if __name__ == "__main__":
    asyncio.run(main())
