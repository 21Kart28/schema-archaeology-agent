# Use it from Claude Code or Claude Desktop

The same tools run as an MCP server, so a chat client can explore a database of yours. It gets the read tools, the two record tools, and `get_report`, which returns what has been recorded so far as Markdown. Claims go through the same verifier as in the benchmark: one that doesn't hold comes back rejected, with the reason.

From the root of this repo, with Claude Code installed:

```
pip install -e ".[mcp]"
python scripts/make_heldout.py
claude mcp add parts-db -- "$(which schema-archaeology)" "$PWD/data/heldout.sqlite" mcp
```

Then start `claude` and ask it to work out how the tables in parts-db relate. For Claude Desktop, put this in `claude_desktop_config.json` with full paths to the command (`which schema-archaeology` prints it) and to the database, and restart it:

```json
{
  "mcpServers": {
    "parts-db": {
      "command": "/full/path/to/schema-archaeology",
      "args": ["/full/path/to/data/heldout.sqlite", "mcp"]
    }
  }
}
```

Add `--v2` after `mcp` for the tools of `agent_v2`: a claim can have a condition and can be taken back.

For Postgres, pass a URL instead of the file, with a role that can read the tables you want mapped and nothing else ([the role as SQL](least-privilege.md)). Never use a superuser: its SELECT can read files on the server. The server prints a warning on stderr for such a role.

**The rows these tools return go to whatever model your client uses.** Nothing here masks or filters them. Don't point it at data you aren't allowed to send there.
