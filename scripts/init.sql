CREATE ROLE relay_app LOGIN PASSWORD 'relay_demo_pass';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE TABLE leave_balances (
    employee_id text PRIMARY KEY,
    remaining_days smallint NOT NULL CHECK (remaining_days BETWEEN 0 AND 60)
);
INSERT INTO leave_balances VALUES ('E102', 7), ('E103', 11);
ALTER TABLE leave_balances ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_leave ON leave_balances TO relay_app
    USING (employee_id = current_setting('relay.employee_id', true));
GRANT SELECT ON leave_balances TO relay_app;

CREATE TABLE tickets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    request_id uuid UNIQUE NOT NULL,
    employee_id text NOT NULL,
    queue text NOT NULL CHECK (queue IN ('HR', 'IT')),
    summary text NOT NULL CHECK (length(summary) BETWEEN 1 AND 420),
    created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE tickets ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_ticket ON tickets TO relay_app
    USING (employee_id = current_setting('relay.employee_id', true))
    WITH CHECK (employee_id = current_setting('relay.employee_id', true));
GRANT SELECT, INSERT ON tickets TO relay_app;
GRANT USAGE ON SEQUENCE tickets_id_seq TO relay_app;
