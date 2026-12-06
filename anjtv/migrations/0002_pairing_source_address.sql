-- REQ-021: where a pairing was requested from, so a device asking again replaces its own code.
ALTER TABLE anjtv_device_pairings ADD COLUMN source_address TEXT;
