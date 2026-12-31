"""``python -m shiny_egg``: the editor, or its emulator worker.

The worker is this same program started with
:data:`~shiny_egg.emu.protocol.WORKER_FLAG`, which is read before anything that
would load Qt or the emulator core is imported.
"""

import sys

from shiny_egg.emu.protocol import WORKER_FLAG

if WORKER_FLAG in sys.argv[1:]:
    from shiny_egg.emu.worker import main
else:
    from shiny_egg.app import main

sys.exit(main())
