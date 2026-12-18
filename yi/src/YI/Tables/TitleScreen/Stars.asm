; Where the title stamps a save file's stars and the score that earns one: the block of
; six 2x2 stars starts at nametable row StarRow, column StarColumn (World 1's; each
; world's is two columns on), and a level's star shows from score StarScore.
; CODE_gm_load_title_screen loads them as immediates. Included by Banks/Bank17.asm.

!Define_YI_Title_StarRow = 20
!Define_YI_Title_StarColumn = 16
!Define_YI_Title_StarScore = $0064
