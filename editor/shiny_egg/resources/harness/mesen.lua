-- Shiny Egg's harness for Mesen: Test > Test Level Externally.
--
-- The editor starts Mesen as `Mesen <rom> mesen.lua --doNotSaveSettings
-- --Debug.ScriptWindow.AllowIoOsAccess=true
-- --Debug.ScriptWindow.AllowNetworkAccess=true ...` and listens on a
-- localhost port it passes in SHINY_EGG_HOST and SHINY_EGG_PORT
-- (shiny_egg/external_run.py). This script dials back, runs the one program
-- the editor sends -- the entry into the tested level, as WRITE and WAIT
-- lines -- and says goodbye, leaving the game to the person playing.
--
-- Wire format, both ways: "<len> <body>". Each idle frame the harness sends
-- RDY and reads one message: "PROGRAM\n<lines>" or "BYE". A program is run a
-- step at a time from the endFrame event and answered once, "OK" or
-- "ERR <line>: <why>".
--
--   WRITE <memory> <hex address> <hex bytes>   memory: wram, gsuram or rom
--   WAIT <hex wram address> <hex byte> <frames>
--
-- A WAIT holds the rest of the program until a frame ends with that byte of
-- work RAM at that value; the lines after it run in the same frame. The
-- addresses are the editor's, read from the disassembly's symbols.

local function log(msg)
  pcall(emu.displayMessage, "Shiny Egg", tostring(msg))
  pcall(emu.log, "[shiny egg] " .. tostring(msg))
end

-- ── Transport ────────────────────────────────────────────────────────────────

-- Seconds a read waits. The editor answers an RDY immediately, so this only
-- bounds a stall.
local RECV_TIMEOUT = 2.0

local ok, socket = pcall(require, "socket.core")
if not ok then
  log("LuaSocket is unavailable: Mesen must be started with "
    .. "--Debug.ScriptWindow.AllowIoOsAccess=true and AllowNetworkAccess=true ("
    .. tostring(socket) .. ")")
  return
end

local host = os.getenv("SHINY_EGG_HOST") or "127.0.0.1"
local port = tonumber(os.getenv("SHINY_EGG_PORT") or "")
if not port then
  log("SHINY_EGG_PORT is not set: there is no editor to answer")
  return
end

local client = socket.tcp()
client:settimeout(RECV_TIMEOUT)
local connected, why = client:connect(host, port)
if not connected then
  log("could not reach the editor at " .. host .. ":" .. port .. ": " .. tostring(why))
  return
end

local alive = true

-- One message, framed, over as many sends as it takes.
local function send(body)
  local data = tostring(#body) .. " " .. body
  local i = 1
  while i <= #data do
    local sent, err, partial = client:send(data, i)
    if sent then
      i = sent + 1
    else
      if partial and partial > 0 then i = partial + 1 end
      if err ~= "timeout" then
        alive = false
        return false
      end
    end
  end
  return true
end

-- One framed message, or nil once the link is gone.
local function receive()
  local length = ""
  while true do
    local c, err = client:receive(1)
    if not c then
      alive = false
      log("the editor stopped answering: " .. tostring(err))
      return nil
    end
    if c == " " then break end
    length = length .. c
  end
  local body, err = client:receive(tonumber(length))
  if not body then
    alive = false
    log("the editor stopped answering: " .. tostring(err))
  end
  return body
end

-- ── Memory ───────────────────────────────────────────────────────────────────

local MEMORY = {
  wram = emu.memType.snesWorkRam,
  rom = emu.memType.snesPrgRom,
  gsuram = emu.memType.gsuWorkRam,
}

-- ── The program ──────────────────────────────────────────────────────────────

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

local program = nil

local function finish(reply)
  program = nil
  send(reply)
  log(reply)
end

-- Run the program as far as this frame takes it.
local function advance()
  while program.at <= #program.steps do
    local step = program.steps[program.at]
    if step.write then
      for k = 0, #step.bytes // 2 - 1 do
        local byte = tonumber(step.bytes:sub(k * 2 + 1, k * 2 + 2), 16)
        emu.write(step.address + k, byte, step.memory)
      end
      program.at = program.at + 1
    else
      local value = emu.read(step.address, MEMORY.wram, false) & 0xFF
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
  if not alive then return end
  if program then
    advance()
    return
  end
  if not send("RDY") then return end
  local message = receive()
  if message == nil then return end
  if message == "BYE" then
    alive = false
    client:close()
    log("the level is entered; the editor has let go")
  elseif message:sub(1, 8) == "PROGRAM\n" then
    local steps, err = parse(message:sub(9))
    if not steps then
      send("ERR " .. err)
      return
    end
    program = { steps = steps, at = 1, waited = 0 }
    advance()
  else
    send("ERR no message is called " .. message)
  end
end

emu.addEventCallback(function()
  local fine, err = pcall(tick)
  if not fine then
    -- Said to the editor too, which is waiting on the program's answer.
    pcall(send, "ERR " .. tostring(err))
    alive = false
    log("stopped: " .. tostring(err))
  end
end, emu.eventType.endFrame)

log("connected to the editor at " .. host .. ":" .. port)
