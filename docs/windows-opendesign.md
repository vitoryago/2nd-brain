# Bro Windows with OpenDesign

Install from the repository root in an activated Windows virtual environment with Tk support. Supply OPENDESIGN_API_KEY through your local secret manager or process environment.

~~~powershell
python -m pip install -e ".[windows]"
$env:BRO_PROVIDER = "opendesign"
$env:BRO_MODEL = "deepseek-v4.1-flash-eco-1214"
$env:BRO_WINDOWS_MEMORY = "1"
$env:BRO_MOTION = "1"
$env:BRO_DELIVERY_CHECK = "1"
$env:BRO_MAX_ACTIONS = "4"
$env:BRO_SETTLE_MS = "75"
bro-desktop
~~~

The desktop uses the Windows cursor and checks focus and control identity. Use the stop control or Esc during movement to interrupt. Start in simulation mode. Live planning can send screenshots, accessibility labels, window titles and task context to the configured provider. Keep sensitive windows closed. Local history uses Windows DPAPI.

The integration derives from the frozen round 39 source (lab digest 984c8d6893357336a06ace477488a9d259235406959bb58116ac98b403f92083) with subsequent Windows adaptations. The isolated browser benchmark used two explicit links per site. Its timing excludes application startup and does not predict native cursor or remote inference latency. Only eight legacy tasks had successful paired results. The independent swarm, private credentials, browser traces and local launcher are outside this package.
