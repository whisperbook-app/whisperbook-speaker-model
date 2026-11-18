#!/usr/bin/env bash
# Download the phase-1 data and base model into ignored folders, pinned to the revisions the owner
# approved on 2026-11-18 (docs/phase-1.md, "Files phase 1 needs"). Re-running skips files already present.
#
#   data/pdnc/       PDNC: 2 index CSVs + 3 files for each of the 20 public-domain novels (23.1 MB)
#   data/litbank/    LitBank quotations: .ann + .txt for 87 samples (1.10 MB)
#   models/ettin-encoder-150m/   Ettin 150M weights, tokenizer, config, model card (600.9 MB)
#
# Left out on purpose: the 8 PDNC novels and 8 LitBank samples that may still be under copyright in the
# EU, and LitBank's Pride and Prejudice and Dickens samples (test sets).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PDNC_REV=e507a27b89a85c1e9710a897ad0b3f5a9ad73dc4
LITBANK_REV=3e50db0ffc033d7ccbb94f4d88f6b99210328ed8
ETTIN_REV=45d08642849e5c5701b162671ac811b7654bfd9f

get() {  # url dest
  [ -s "$2" ] && return 0
  mkdir -p "$(dirname "$2")"
  curl -fsSL --retry 3 -o "$2.part" "$1" && mv "$2.part" "$2"
}

PDNC_NOVELS=(
  AlicesAdventuresInWonderland
  AnneOfGreenGables
  DaisyMiller
  Emma
  HardTimes
  MansfieldPark
  NightAndDay
  NorthangerAbbey
  OliverTwist
  Persuasion
  PrideAndPrejudice
  SenseAndSensibility
  TheAgeOfInnocence
  TheAwakening
  TheGambler
  TheInvisibleMan
  TheManWhoWasThursday
  ThePictureOfDorianGray
  TheSignOfTheFour
  TheSportOfTheGods
)
P="https://raw.githubusercontent.com/Priya22/project-dialogism-novel-corpus/$PDNC_REV"
for f in PDNC-Novel-Index.csv PDNC-Author-Index.csv; do get "$P/$f" "$ROOT/data/pdnc/$f"; done
for n in "${PDNC_NOVELS[@]}"; do
  for f in novel_text.txt quotation_info.csv character_info.csv; do get "$P/data/$n/$f" "$ROOT/data/pdnc/data/$n/$f"; done
done

LITBANK_IDS=(
  11_alices_adventures_in_wonderland
  24_o_pioneers
  27_far_from_the_madding_crowd
  32_herland
  33_the_scarlet_letter
  36_the_war_of_the_worlds
  41_the_legend_of_sleepy_hollow
  44_the_song_of_the_lark
  45_anne_of_green_gables
  60_the_scarlet_pimpernel
  62_a_princess_of_mars
  73_the_red_badge_of_courage_an_episode_of_the_american_civil_war
  74_the_adventures_of_tom_sawyer
  76_adventures_of_huckleberry_finn
  77_the_house_of_the_seven_gables
  78_tarzan_of_the_apes
  84_frankenstein_or_the_modern_prometheus
  95_the_prisoner_of_zenda
  105_persuasion
  110_tess_of_the_durbervilles_a_pure_woman
  113_the_secret_garden
  120_treasure_island
  145_middlemarch
  155_the_moonstone
  158_emma
  160_the_awakening_and_selected_short_stories
  171_charlotte_temple
  174_the_picture_of_dorian_gray
  208_daisy_miller_a_study
  209_the_turn_of_the_screw
  215_the_call_of_the_wild
  217_sons_and_lovers
  219_heart_of_darkness
  233_sister_carrie_a_novel
  238_dear_enemy
  271_black_beauty
  345_dracula
  367_country_of_the_pointed_firs
  432_the_ambassadors
  472_the_house_behind_the_cedars
  502_desert_gold
  514_little_women
  521_the_life_and_adventures_of_robinson_crusoe
  541_the_age_of_innocence
  543_main_street
  550_silas_marner
  599_vanity_fair
  711_allan_quatermain
  768_wuthering_heights
  805_this_side_of_paradise
  829_gullivers_travels_into_several_remote_nations_of_the_world
  876_life_in_the_ironmills_or_the_korl_woman
  932_the_fall_of_the_house_of_usher
  940_the_last_of_the_mohicans_a_narrative_of_1757
  969_the_tenant_of_wildfell_hall
  974_the_secret_agent_a_simple_tale
  1064_the_masque_of_the_red_death
  1206_the_flying_u_ranch
  1245_night_and_day
  1260_jane_eyre_an_autobiography
  1327_elizabeth_and_her_german_garden
  1661_the_adventures_of_sherlock_holmes
  1695_the_man_who_was_thursday_a_nightmare
  2084_the_way_of_all_flesh
  2095_clotelle_a_tale_of_the_southern_states
  2166_king_solomons_mines
  2489_moby_dick
  2775_the_good_soldier
  2807_to_have_and_to_hold
  2814_dubliners
  2852_the_hound_of_the_baskervilles
  3268_the_mysteries_of_udolpho
  3457_the_man_of_the_forest
  4051_lady_bridget_in_the_nevernever_land_a_story_of_australian_life
  4217_a_portrait_of_the_artist_as_a_young_man
  4276_north_and_south
  4300_ulysses
  5230_the_invisible_man_a_grotesque_romance
  5348_ragged_dick_or_street_life_in_new_york_with_the_bootblacks
  6053_evelina_or_the_history_of_a_young_ladys_entrance_into_the_world
  6593_history_of_tom_jones_a_foundling
  8867_the_magnificent_ambersons
  9830_the_beautiful_and_damned
  11231_bartleby_the_scrivener_a_story_of_wallstreet
  16357_mary_a_fiction
  18581_adrift_in_new_york_tom_and_florence_braving_the_world
  41286_miss_marjoribanks
)
L="https://raw.githubusercontent.com/dbamman/litbank/$LITBANK_REV/quotations/tsv"
for i in "${LITBANK_IDS[@]}"; do
  for ext in ann txt; do get "$L/${i}_brat.$ext" "$ROOT/data/litbank/quotations/${i}_brat.$ext"; done
done

E="https://huggingface.co/jhu-clsp/ettin-encoder-150m/resolve/$ETTIN_REV"
for f in config.json tokenizer.json tokenizer_config.json special_tokens_map.json README.md pytorch_model.bin; do
  get "$E/$f" "$ROOT/models/ettin-encoder-150m/$f"
done
echo "fd77a88ef9599bf8698811e3d6010fc1c4a48bf2149cd56d49b146469b394754  $ROOT/models/ettin-encoder-150m/pytorch_model.bin" | shasum -a 256 -c

(cd "$ROOT/data/pdnc" && find . -type f ! -name SHA256SUMS | sort | xargs shasum -a 256 > SHA256SUMS)
(cd "$ROOT/data/litbank" && find . -type f ! -name SHA256SUMS | sort | xargs shasum -a 256 > SHA256SUMS)
(cd "$ROOT/models/ettin-encoder-150m" && shasum -a 256 ./* | grep -v SHA256SUMS > SHA256SUMS)
du -sh "$ROOT/data/pdnc" "$ROOT/data/litbank" "$ROOT/models/ettin-encoder-150m"
find "$ROOT/data/pdnc" -name '*.csv' -o -name '*.txt' | wc -l
find "$ROOT/data/litbank" -name '*_brat.*' | wc -l
