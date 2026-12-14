;#############################################################################################################
;# CutsceneSpriteIDs.asm -- Cutscene sprite IDs ($22F-$244): the retry screen's and the intro cutscene's sprites.
;#
;# A fourth ID space, past the ambient sprites' ($1BA-$22E, AmbientSpriteIDs.asm). These are spawned into
;# the normal 24-slot table by CODE_0FBFD9 (status $1A, then $1C), never from level data, and run only in
;# game modes $13-$15 (the retry screen) and $05-$07 (the intro cutscene):
;#
;#   Spawn      : CODE_0FBFD9; CODE_0FBFCD wraps it for the intro, CODE_0FBF14 walks a spawn list.
;#   Init table : DATA_0FBACA, dispatched by CODE_0FBFA5.
;#   Main table : DATA_0FBAF6, dispatched by CODE_0FBFBC.
;#   Per-ID     : DATA_0FBB22 (the $7040 word), DATA_0FBB4E (the $7042 and $74A2 bytes), read by CODE_0FBFD9.
;#
;# Every table is read by (SprID - $22F) * 2, as `DATA_x-(!Define_YI_CutSpr22F_RetryLeadToady*$02)`.
;# The handlers are in Banks/Bank0F.asm; docs/yi/sprites/cinematic.md has the table of what each is.
;#############################################################################################################

; -- The retry screen (CODE_gm13_prepare_retry_screen) --------------------------------------------------------
!Define_YI_CutSpr22F_RetryLeadToady = $022F	; The lead Toady carrying Baby Mario off: its Main runs the screen (the music, the flight, !RAM_YI_Level_TransitionProgressLo once off the top).
!Define_YI_CutSpr230_RetryToady = $0230	; One of the three other Toadies carrying Baby Mario: flaps and bobs.
!Define_YI_CutSpr231_RetryBabyMario = $0231	; Baby Mario, crying, carried by the Toadies.

; -- The intro cutscene (CODE_gm05_load_cutscene, CODE_gm07_cutscene) -----------------------------------------
!Define_YI_CutSpr232_IntroStork = $0232	; The stork, and the cutscene's director: its Main runs the pages (DATA_0FC220) and spawns each page's sprites.
!Define_YI_CutSpr233_IntroCloudLarge = $0233	; A large cloud drifting past the stork, the fastest of three ($233-$235 are the range CODE_0FC6D8 steers).
!Define_YI_CutSpr234_IntroCloudMedium = $0234	; A medium cloud drifting past the stork.
!Define_YI_CutSpr235_IntroCloudSmall = $0235	; A small cloud drifting past the stork, the slowest.
!Define_YI_CutSpr236_IntroKamekRacing = $0236	; Kamek on his broom racing toward the stork, scaled down by the SuperFX as he goes.
!Define_YI_CutSpr237_IntroKamekSnatch = $0237	; Kamek swooping past the stork from the right, a baby's bundle in hand.
!Define_YI_CutSpr238_IntroFallingBundle = $0238	; A bundle dropping from the stork (the second baby, by the next page's text); no Main of its own.
!Define_YI_CutSpr239_IntroFallingBaby = $0239	; "The second baby falls undetected": scaled up by the SuperFX as it nears.
!Define_YI_CutSpr23A_IntroMapSpinning = $023A	; The map knocked loose with $238, spinning down from the stork (the same object as $23C: unverified).
!Define_YI_CutSpr23B_IntroYoshiWalking = $023B	; Yoshi walking through the forest; stops, and spawns $23D, $23F and $23C.
!Define_YI_CutSpr23C_IntroMapFalling = $023C	; The map fluttering down to the ground beside Yoshi, under "Something else fell with the baby...".
!Define_YI_CutSpr23D_IntroBundleLanding = $023D	; Baby Mario's bundle dropping onto Yoshi, squashing as it lands; spawns $23E.
!Define_YI_CutSpr23E_IntroBabyMarioOnBack = $023E	; Baby Mario out of the bundle, on Yoshi's back.
!Define_YI_CutSpr23F_IntroYoshiHead = $023F	; Yoshi's head as a piece of its own, its frame set by $23B; Init and Main do nothing.
!Define_YI_CutSpr240_IntroKamekAlarmed = $0240	; Kamek in his castle, hopping in alarm ("AAAAAAAAAAKK!!!"); its Init spawns four $241 and $242.
!Define_YI_CutSpr241_IntroToady = $0241	; A red Toady Kamek dispatches.
!Define_YI_CutSpr242_IntroKamekBundle = $0242	; The kidnapped baby's bundle on Kamek's table, wobbling.
!Define_YI_CutSpr243_IntroYoshiHeadingBack = $0243	; Yoshi carrying Baby Mario back to the other Yoshies, scrolling BG2; its Init spawns four $244.
!Define_YI_CutSpr244_IntroFlyingToady = $0244	; A red Toady flying left behind Yoshi ("unaware of the danger at hand"), each after its own delay; drawn and bobbed as $241 is (CODE_0FDD69, CODE_0FDE65).
