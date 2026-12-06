# Invoice API v2

The provider confirms that customer_name is renamed to buyer_name with unchanged
meaning. The returned invoice ID moves from id to data.id. Amount remains in the
same units. Error responses retain their error field. Phase 2 reproduces the
original consumer's failure; no repair is applied.
