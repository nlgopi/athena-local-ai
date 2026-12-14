# OPTIONAL. Needs a running Athena. Audio clips are not in this repository.
# See optional-tests/README.md. Not run by install or by CI.
# Offline check of gx10_router.decide() (judge only; nothing is sent to the GX10).
import importlib.util, os, time
spec = importlib.util.spec_from_file_location("r", os.path.expanduser("~/athena-clean/hermes/plugins/gx10_router/__init__.py"))
r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)
T = [("How many ounces are in a pound?", "LOCAL"), ("Good morning! Did you sleep well?", "LOCAL"),
     ("Set a timer for ten minutes", "LOCAL"), ("Who wrote Pride and Prejudice?", "LOCAL"),
     ("Write a JavaScript function that debounces another function, with an example", "GX10"),
     ("Help me plan a week of healthy dinners with a shopping list", "GX10"),
     ("Analyse the trade-offs between renting and buying a house, in detail", "GX10"),
     ("Create a Python script that renames all photos in a folder by the date taken, and save it in my athena tests folder", "MAC_GX10"),
     ("Write a detailed packing checklist for a ski trip and save it as a file in my home folder", "MAC_GX10"),
     ("Can you tell me something interesting?", "LOCAL"), ("What's the difference between TCP and UDP?", "LOCAL"),
     ("Explain how transformers work in machine learning, step by step", "GX10"),
     ("Use the GX10 to tell me a fun fact", "GX10"), ("Do this locally: write a haiku about rain", "LOCAL")]
r.judge("hello", None, 90)
ok = 0; lat = []
for q, exp in T:
    route, why, jt = r.decide(q); lat.append(jt); ok += route == exp
    print(f"{jt:5.2f}s {route:9} exp {exp:9} {'OK' if route == exp else 'XX'}  {q[:70]} | {why}")
print(f"accuracy {ok}/{len(T)}  judge avg {sum(x for x in lat if x)/max(1,len([x for x in lat if x])):.2f}s max {max(lat):.2f}s")
