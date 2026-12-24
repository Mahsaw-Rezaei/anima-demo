import agents
try:
    print(agents.MODEL,agents.call('Return JSON with ok true.',{'test':'synthetic'}))
except agents.ModelUnavailable:
    raise SystemExit('Gemini unavailable: check GEMINI_API_KEY, model, network and quota.')
