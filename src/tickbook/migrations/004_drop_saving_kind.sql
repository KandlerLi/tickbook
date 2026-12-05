-- Savings are expenses with a category now; the CHECK constraints still allow the old value.
UPDATE defaults SET kind = 'expense' WHERE kind = 'saving';
UPDATE month_entries SET kind = 'expense' WHERE kind = 'saving';
