-- Shiny Egg's harness for BizHawk: Test > Test Level Externally.
--
-- The editor starts EmuHawk as `EmuHawk --socket_ip=127.0.0.1
-- --socket_port=<port> --lua=bizhawk.lua <rom>` and listens on that port
-- (shiny_egg/external_run.py); BizHawk's comm socket dials it. This script
-- runs the one program the editor sends -- the entry into the tested level,
-- as WRITE and WAIT lines -- and says goodbye, leaving the game to the person
-- playing. mesen.lua speaks the same protocol.
--
-- Wire format, both ways: "<len> <body>". comm.socketServerSend adds the
-- prefix to what this sends and comm.socketServerResponse strips it from what
-- arrives. Each idle frame the harness sends RDY and reads one message:
-- "PROGRAM\n<lines>" or "BYE". A program is run a step a frame at most and
-- answered once, "OK" or "ERR <line>: <why>".
--
--   WRITE <memory> <hex address> <hex bytes>   memory: wram, gsuram or rom
--   WAIT <hex wram address> <hex byte> <frames>
--
-- A WAIT holds the rest of the program until a frame ends with that byte of
-- work RAM at that value; the lines after it run in the same frame. The
-- addresses are the editor's, read from the disassembly's symbols. The
-- program runs at full speed, the sound off; both are put back after.

local function log(msg)
  console.log("[shiny egg] " .. tostring(msg))
end

-- A SuperFX cartridge's RAM is its CARTRAM domain.
local MEMORY = { wram = "WRAM", rom = "CARTROM", gsuram = "CARTRAM" }

local function parse(text)
  local steps = {}
  local number = 0
  for line in text:gmatch("[^\n]+") do
    number = number + 1
    local words = {}
    for word in line:gmatch("%S+") do words[#words + 1] = word end
    if words[1] == "WRITE" and #words == 4 and MEMORY[words[2]] and #words[4] % 2 == 0 then
      steps[#steps + 1] = {
        line = number, write = true, memory = MEMORY[words[2]],
        address = tonumber(words[3], 16), bytes = words[4],
      }
    elseif words[1] == "WAIT" and #words == 4 then
      steps[#steps + 1] = {
        line = number, address = tonumber(words[2], 16),
        value = tonumber(words[3], 16), frames = tonumber(words[4]),
      }
    else
      return nil, "line " .. number .. " is not a step: " .. line
    end
  end
  return steps
end

local function fast(on)
  client.speedmode(on and 6399 or 100)
  emu.limitframerate(not on)
  client.SetSoundOn(not on)
end

local program = nil
local alive = true

local function finish(reply)
  program = nil
  fast(false)
  comm.socketServerSend(reply)
  log(reply)
end

-- Run the program as far as this frame takes it.
local function advance()
  while program.at <= #program.steps do
    local step = program.steps[program.at]
    if step.write then
      for k = 0, #step.bytes // 2 - 1 do
        local byte = tonumber(step.bytes:sub(k * 2 + 1, k * 2 + 2), 16)
        memory.write_u8(step.address + k, byte, step.memory)
      end
      program.at = program.at + 1
    else
      local value = memory.read_u8(step.address, MEMORY.wram)
      if value == step.value then
        program.at = program.at + 1
        program.waited = 0
      elseif program.waited >= step.frames then
        finish(string.format("ERR %d: $%02X was not reached in %d frames; it is $%02X",
          step.line, step.value, step.frames, value))
        return
      else
        program.waited = program.waited + 1
        return
      end
    end
  end
  finish("OK")
end

local function tick()
  if not alive or not comm.socketServerIsConnected() then return end
  if program then
    advance()
    return
  end
  comm.socketServerSend("RDY")
  local message = comm.socketServerResponse()
  if message == nil or message == "" then return end
  if message == "BYE" then
    alive = false
    log("the level is entered; the editor has let go")
  elseif message:sub(1, 8) == "PROGRAM\n" then
    local steps, err = parse(message:sub(9))
    if not steps then
      comm.socketServerSend("ERR " .. err)
      return
    end
    program = { steps = steps, at = 1, waited = 0 }
    fast(true)
    advance()
  else
    comm.socketServerSend("ERR no message is called " .. message)
  end
end

-- Milliseconds a read waits. The editor answers an RDY immediately, so this only
-- bounds a stall.
comm.socketServerSetTimeout(2000)

-- BizHawk forbids frameadvance inside an event callback, so the script owns
-- the frame loop. Frames keep advancing whatever a tick does.
while true do
  local fine, err = pcall(tick)
  if not fine then
    -- Said to the editor too, which is waiting on the program's answer.
    pcall(comm.socketServerSend, "ERR " .. tostring(err))
    pcall(fast, false)
    alive = false
    log("stopped: " .. tostring(err))
  end
  emu.frameadvance()
end
