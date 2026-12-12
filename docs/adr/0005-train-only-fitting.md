# ADR 0005 - Fit on the training split only

**Decision.** Range bounds (contract) and normalisation statistics (gold) are computed from the training split and applied to both splits; a test asserts that changing test values does not change the fitted parameters.

**Why.** Using test data to fit preprocessing leaks information into any downstream model evaluated on that test split.

**Consequence.** A test row outside the training envelope is flagged; on the real archive no test row is (E1).
