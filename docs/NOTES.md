# Design notes

## Command packet (6 bytes)

| byte | content |
|---|---|
| 0 | `[5:0]` opcode, `[6]` x0[8], `[7]` x1_w[8] |
| 1 | x0[7:0] |
| 2 | y0 |
| 3 | x1 (line) or width (rect), low 8 bits |
| 4 | y1 (line) or height (rect) |
| 5 | colour, RGB332 (`RRRGGGBB`) |

Opcodes: `0x01` rect fill, `0x02` line, `0x04` page flip.

## Flow of a frame

UART RX -> packet assembler -> 16-entry FIFO -> sequencer -> rect/line engine -> framebuffer port A.
The VGA scanner reads port B of the *front* buffer; a page flip swaps the buffers at the next vsync.

## Things learned while bringing it up

- Check pin constraints against the real board before blaming the logic.
- Board buttons were active-high; the on-board USB-UART was wired to the ARM, not the FPGA.
- Double buffering needs a CDC-safe flip (toggle handshake) - a flip sampled by a level in the wrong
  clock domain is lost most of the time.
