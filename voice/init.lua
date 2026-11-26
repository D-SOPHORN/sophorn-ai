-- Khmer dictation hotkey (loaded from ~/.hammerspoon/init.lua)
-- ⌃⌥Space: start recording → ⌃⌥Space again: stop, transcribe with Gemini, paste into the app
-- that was in front when recording started. (Not plain ⌥Space: the Claude desktop app uses that
-- for its Quick Entry window, which stole focus and received the paste.)
local KD = os.getenv("HOME") .. "/khmer-dictate/kd.py"
local recording, busy = false, false
local badge, target = nil, nil

local function show(msg)
  if badge then hs.alert.closeSpecific(badge) end
  badge = hs.alert.show(msg, { textSize = 22, radius = 14, fillColor = { white = 0.1, alpha = 0.85 } }, "forever")
end
local function hide()
  if badge then hs.alert.closeSpecific(badge); badge = nil end
end

hs.hotkey.bind({ "ctrl", "alt" }, "space", function()
  if busy then return end
  if not recording then
    target = hs.application.frontmostApplication()
    hs.task.new("/usr/bin/python3", nil, { KD, "toggle" }):start()
    recording = true
    hs.sound.getByName("Tink"):play()
    show("🎙  កំពុងថត… (⌃⌥Space ដើម្បីបញ្ឈប់)")
  else
    recording, busy = false, true
    hs.sound.getByName("Pop"):play()
    show("⏳  កំពុងបំប្លែងជាអក្សរ…")
    hs.task.new("/usr/bin/python3", function(code, out, err)
      busy = false
      hide()
      local text = (out or ""):gsub("%s+$", "")
      if code ~= 0 or text == "" or text == "EMPTY" then
        hs.alert.show("⚠️  មិនបានអក្សរទេ — សាកម្ដងទៀត", 2)
        return
      end
      hs.pasteboard.setContents(text)
      if target and target ~= hs.application.frontmostApplication() then
        target:activate()
        hs.timer.doAfter(0.25, function() hs.eventtap.keyStroke({ "cmd" }, "v") end)
      else
        hs.eventtap.keyStroke({ "cmd" }, "v")
      end
    end, { KD, "toggle" }):start()
  end
end)
