"""What a user can change so that a claim can be checked. By reason code, see SPEC section 3."""

TIPS = {
    "claim_unclear": "Write one short sentence: what changed, how much, where and when.",
    "size_unclear": "Keep one size, in hectares, acres, square kilometres or percent of a lake.",
    "place_unclear": "Add the name of a town, lake or district, and the country.",
    "date_unclear": "Add a month and a year, such as “in July 2025”.",
    "language_not_supported": "Translate the claim into English first.",
    "type_not_supported": "Try a claim about burnt land, a lake that lost water or lost forest.",
    "not_physical": "Check the change itself: how much land burned, or how far the lake shrank.",
    "before_archive": "Try a later period. Lakes and forest also need images from a year before.",
    "no_scenes": "Correct the dates. For something very recent, try again in a few days.",
    "too_small_to_see": "Pick a claim about at least 5 hectares, about seven football pitches.",
    "too_brief": "Pick a claim about a state that lasted at least a week.",
    "cloud_cover": "Mark a smaller area on the map, or try dates a few weeks later.",
    "part_of_region": "Check one place at a time, and compare it with a claim about that place.",
    "other_fires_nearby": "Find out whether the number counts one fire or several.",
    "cut_off": "Mark the whole fire or lake on the map, so that it is measured to its edge.",
}
