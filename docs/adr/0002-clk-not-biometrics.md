# ADR 0002: CLK privacy matching instead of biometrics or shared lists
Status: accepted. Context: charities will not share beneficiary lists;
biometrics are costly and exclude people whose prints fail. Decision:
keyed Bloom-filter (CLK) encoding with Arabic role-prefixed skeleton
bigrams; only bit arrays cross organisational boundaries. Consequences:
documented frequency-attack limits; secret rotation per round required.
