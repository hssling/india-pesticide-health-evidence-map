# Deviations from the analysis plan

Study 27. This file is empty at registration (v0.1.0).

**Convention.** After the plan is frozen, every change to a rule, a model, a source, a search or a data table is logged
here before it is used, one row per change, in date order, with a running id (DEV-1, DEV-2, ...). Each row states the
date, the change, whether results had been seen when it was made (yes or no, and which), and the reason. A change made
after results were seen says what the results were. A data addition that changes no rule (for example a CAS number or
an alias for a name the tables did not know) is logged in the same way. Nothing in the frozen plan is edited; the plan
is read together with this log.

| id | date | change | results seen (yes/no) | reason |
|---|---|---|---|---|
