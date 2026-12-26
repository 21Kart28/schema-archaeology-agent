"""Explore an undocumented database and say what was found, with the query behind each claim.

The tool, in the order a run goes through it:

    cli.py              the command line
    db.py               read-only access to SQLite and Postgres, with a time limit on every query
    tools.py            the tools the model can call, and the notebook its claims go in
    verify.py           the check a claim has to pass before it is accepted
    agent.py            the loop: model, tool calls, results, until finish or a limit
    llm.py              the only file that talks to a model, and a fake one for the tests
    report.py           report.md from what was recorded
    checks.py           SQL files from a report, to run again later
    profiler.py         the same job without a model. Its checks are in profiler_issues.py
    tools_v2.py         version 2 of the tools, only with --v2. rivals.py belongs to it
    mcp_server.py       the same tools for an MCP client

Two seams have a declared type: db.Database, which both databases fit, and llm.LLM, which
the real model, the scripted one and the played-back one fit. The functions that other
files call are annotated. The code inside them mostly isn't.

The benchmark. It reads ground_truth/ and results/, so it only works from a checkout:

    baselines.py        the systems the agent is compared with
    evaluate.py         runs every system on every database and writes the tables
    score.py            compares a report with an answer key
    misses.py           sorts every miss and false claim by cause
    fieldtest.py        the two public databases nobody planted anything in
    injection.py        the database with instructions hidden in its rows
"""
