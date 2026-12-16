"""``python -m shiny_egg``: the editor, its emulator worker, or Import Image's
engine.

Each child is this same program started with its flag
(:data:`~shiny_egg.emu.protocol.WORKER_FLAG`,
:data:`~shiny_egg.image_import_child.FLAG`), which is read before anything
that would load Qt or the emulator core is imported.
"""

import sys

from shiny_egg.emu.protocol import WORKER_FLAG
from shiny_egg.image_import_child import FLAG as IMAGE_IMPORT_FLAG

if WORKER_FLAG in sys.argv[1:]:
    from shiny_egg.emu.worker import main
elif IMAGE_IMPORT_FLAG in sys.argv[1:]:
    from shiny_egg.image_import_child import main
else:
    from shiny_egg.app import main

sys.exit(main())
