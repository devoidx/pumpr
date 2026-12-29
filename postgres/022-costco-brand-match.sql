-- Costco Gloucester's feed brand is "COSTCO GLOUCESTER", without "WHOLESALE",
-- so the 'COSTCO WHOLESALE' flag from 019 never matched it and the "cheapest"
-- social posts could name it. Flag plain 'COSTCO', which is a substring of
-- every Costco brand text.
--
-- The 'COSTCO WHOLESALE' row stays: it holds the logo, and brand statistics use
-- the longest matching name. display_name is copied from it so Gloucester is
-- grouped with the other Costco stations there. Safe to run more than once.
INSERT INTO brands (name, display_name, membership_required)
SELECT 'COSTCO', display_name, TRUE
FROM brands
WHERE name = 'COSTCO WHOLESALE'
ON CONFLICT (name) DO UPDATE SET membership_required = TRUE;
