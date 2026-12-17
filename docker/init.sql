-- login used by the tools, can read everything and write nothing
CREATE ROLE reader LOGIN PASSWORD 'reader' IN ROLE pg_read_all_data;
