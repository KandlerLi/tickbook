-- Order is set by hand now: number each user's defaults in the order the month view showed them
-- (day, then sort, then name), and let a month override the order of its own entries.
UPDATE defaults SET sort = (
    SELECT rn FROM (
        SELECT id, ROW_NUMBER() OVER (
            PARTITION BY user_id ORDER BY COALESCE(day, 32), sort, name COLLATE NOCASE, id
        ) AS rn FROM defaults
    ) AS r WHERE r.id = defaults.id
);
ALTER TABLE month_entries ADD COLUMN sort INTEGER;
