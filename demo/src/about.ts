// What each database and system is, in the words a visitor needs. This is the
// only place to edit when a new one is added. Anything that isn't listed here
// still shows up on the site, under its own name and without a description.

export const REPO = "https://github.com/21Kart28/schema-archaeology-agent";

export interface Database {
  title: string;
  text: string;
  /** Starts the result sentence: "On a database ..., the agent found ..." */
  on: string;
}

const DATABASES: Record<string, Database> = {
  merged: {
    title: "Merged companies",
    text: "The systems of two made-up distributors, dumped into one database after a merger. Both numbered everything from 1, so many columns fit the wrong company's table too. No model has seen it.",
    on: "On a made-up database of two merged companies, which no model has seen",
  },
  fresh: {
    title: "Town hall",
    text: "The back office of a made-up town: permits, water bills, fines, bookings and vendor payments in two old systems. Built after all other databases had been measured, by a separate AI session that wasn't told what would be tested on it.",
    on: "On the back office of a made-up town, which no model has seen",
  },
  heldout: {
    title: "Parts distributor",
    text: "A parts distributor's database invented for this test. No model has seen it.",
    on: "On a database invented for this test, which no model has seen",
  },
  sakila_obf: {
    title: "Film rental, renamed",
    text: "The film rental database with every table and column renamed to t_01, c_001. The rows are the original ones, so models can still recognize it.",
    on: "On the Sakila sample database with every name scrambled",
  },
  chinook_obf: {
    title: "Music shop, renamed",
    text: "The music shop database with every table and column renamed to t_01, c_001. The rows are the original ones, so models can still recognize it.",
    on: "On the Chinook sample database with every name scrambled",
  },
  sakila_seeded: {
    title: "Film rental",
    text: "Sakila, a film rental chain. Famous sample data with its real names, so models may remember it.",
    on: "On Sakila, a well-known sample database",
  },
  chinook_seeded: {
    title: "Music shop",
    text: "Chinook, a music shop. Famous sample data with its real names, so models may remember it.",
    on: "On Chinook, a well-known sample database",
  },
};

/** The order databases are listed in: the ones no model has seen come first. */
const ORDER = Object.keys(DATABASES);

/** Real databases, from the field test. They have no score, so no result sentence. */
const REAL: Record<string, Database> = {
  ourairports: {
    title: "OurAirports",
    text: "Every airport, runway and radio frequency that volunteers have entered at ourairports.com. Six tables, 180,000 rows.",
    on: "On OurAirports",
  },
  nycflights: {
    title: "New York flights",
    text: "Every flight that left New York City in 2013, a popular teaching dataset. Five tables, 370,000 rows.",
    on: "On the New York flights",
  },
};

export function aboutDatabase(name: string): Database {
  return DATABASES[name] ?? REAL[name] ?? { title: name.replace(/_/g, " "), text: "", on: `On the ${name} database` };
}

export function sortDatabases(names: string[]): string[] {
  const place = (name: string) => (ORDER.includes(name) ? ORDER.indexOf(name) : ORDER.length);
  return [...new Set(names)].sort((a, b) => place(a) - place(b) || a.localeCompare(b));
}

/** agent: a loop with tools. one call: a single prompt. none: no model at all.
 *  test: a variant that exists to measure what one part of the agent is worth. */
export type Kind = "agent" | "one call" | "none" | "test";

export interface System {
  title: string;
  text: string;
  kind: Kind;
  /** Its claims are recorded without being checked. */
  unchecked?: boolean;
  /** How a sentence calls it, where "the" and the title don't make one. */
  inText?: string;
  /** The database it was improved on. A score there says nothing about others. */
  developedOn?: string;
}

const SYSTEMS: Record<string, System> = {
  agent: {
    title: "Agent",
    text: "Explores with read-only tools and records claims, which are checked.",
    kind: "agent",
  },
  agent_v2: {
    title: "Agent, version 2",
    text: "The same agent with three more abilities: it can take a claim back, say for which rows a relationship holds, and it is told which other keys the same values fit.",
    kind: "agent",
    inText: "version 2 of the agent",
    developedOn: "merged",
  },
  agent_notes: {
    title: "Agent, notes first",
    text: "The same agent, told to read the database's own tables of notes and codes before anything else.",
    kind: "agent",
    inText: "the agent that reads the notes first",
    developedOn: "fresh",
  },
  hybrid: {
    title: "Profiler + agent",
    text: "The same agent, starting from what the profiler found.",
    kind: "agent",
  },
  agent_unverified: {
    title: "Agent, no verifier",
    text: "The same agent with the claim checks switched off, to show what they are worth.",
    kind: "test",
    unchecked: true,
  },
  single_shot: {
    title: "One prompt",
    text: "One model call that sees every table's columns and five rows. No queries.",
    kind: "one call",
  },
  names_only: {
    title: "Names only",
    text: "One model call that sees only the table names. What it gets right is memory.",
    kind: "one call",
  },
  profiler: {
    title: "Profiler",
    text: "No AI model. Tests every column against every key by measuring the data.",
    kind: "none",
  },
  name_heuristic: {
    title: "Name matching",
    text: "No AI model. Assumes x_id refers to a table called x.",
    kind: "none",
    inText: "name matching",
  },
};

export function aboutSystem(name: string, hasModel: boolean): System {
  return SYSTEMS[name] ?? { title: name.replace(/_/g, " "), text: "", kind: hasModel ? "test" : "none" };
}

/** A run on the database that the system was improved on. It is shown, and never used as a result. */
export const inDevelopment = (row: { system: string; dataset: string }) =>
  SYSTEMS[row.system]?.developedOn === row.dataset;

export const systemOrder = (name: string) => {
  const place = Object.keys(SYSTEMS).indexOf(name);
  return place < 0 ? Object.keys(SYSTEMS).length : place;
};

/** claude-opus-5-6 -> Opus 5.6. A name with another shape is shown as it is. */
export function modelName(model: string): string {
  const parts = model.match(/^claude-([a-z]+)-(\d+)-(\d+)/);
  return parts ? `${parts[1][0].toUpperCase()}${parts[1].slice(1)} ${parts[2]}.${parts[3]}` : model;
}
