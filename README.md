# RecurAI

**Have we fixed this before?** RecurAI helps engineers compare a new complaint with an older incident, an unsuccessful workaround and the release that shipped a fix. Every recommendation stays open to human review.

[Original hosted preview](https://recurai-hackathon.vercel.app/) · [Guided example](https://recurai-hackathon.vercel.app/#/demo) · [Hindsight](https://github.com/vectorize-io/hindsight)

## Which version is this?

This repository contains a new, runnable implementation of the RecurAI review workflow based on the team's public demo. It focuses on investigating regressions. The separately hosted preview is a single HTML file using browser data and rules. The original development folder and Git history were unavailable. The Python service and Hindsight integration here are separate from that hosted preview.

## Run locally

Use Python 3.10 or newer. The default mode needs no credentials, model downloads or third-party Python packages.

```sh
python app.py
```

On Windows, `py -3 app.py` also works. Open [the local app](http://127.0.0.1:8042/). Stop it with Ctrl+C. The server listens only on the loopback interface. It is intended for a single reviewer using synthetic examples.

## Try the same report twice

1. Start on a fresh store. Select **Cart** and click **Investigate report**. Without retrieved evidence the agent asks for history.
2. Click **Save incidents**. This saves three synthetic tickets with failed fixes, shipped changes and reproduction steps. Investigate the unchanged report. When BUG-1042 is retrieved, compare the failed cache extension with the v2.3 cart restoration fix.
3. Select **Guest cart**, then investigate. It describes a 45-minute absence. Click **Save guest policy** and investigate again. When the 30-minute guest rule is retrieved, the recommendation changes to **Expected guest expiry**.
4. Return to **Cart**. A signed-in shopper should still get a possible regression warning. Try **Payment** and **Push alerts** for two further cases.
5. Save a reviewer note, restart the server and query the same symptom again. Inspect the actual entries in **Evidence trail**. Reviewer notes inform the engineer without silently rewriting release history.

The local store uses SQLite at `.local/recur.sqlite3`. Set `RECUR_DB` to a fresh filename for a new rehearsal. The guest policy is a fictional product rule.

## Use Hindsight memory

Use a dedicated, empty test bank on a running [Hindsight](https://hindsight.ai/oss) instance with its own working extraction model. Start the service in a separate terminal. Then configure RecurAI in PowerShell.

```powershell
$env:HINDSIGHT_API_URL = "http://127.0.0.1:8888"
$env:HINDSIGHT_BANK = "recur-demo01"
py -3 app.py
```

On macOS or Linux use `HINDSIGHT_API_URL=http://127.0.0.1:8888 HINDSIGHT_BANK=recur-demo01 python3 app.py`. For a hosted service use its HTTPS API base URL. If authentication is required, supply `HINDSIGHT_API_KEY` through your local secret manager or process environment. Keep it outside the repository. Use a dedicated bank beginning with `recur-`. The server sends the entered text and selected fixtures to that service. Use fictional information only.

- **Retain.** Save incidents writes one document per issue through the [memory endpoint](https://docs.hindsight.ai/api-reference/retain-memories/). Guest corrections have their own document ID. Repeated seeding uses the same IDs. Free-text reviewer notes use unique IDs.
- **Recall.** Each investigation calls [recall](https://docs.hindsight.ai/api-reference/recall-memories/) with the report and product context. The query has no preset issue number. The app displays returned text and uses source document IDs to connect retrieved facts to a small, curated issue catalog. Unknown IDs appear as evidence without authorizing a match.
- **Decide.** Explicit rules check symptom, release, account type, platform and guest inactivity. The release details come from the matching catalog entry. Only a retrieved policy document activates guest expiry. No result automatically reopens a ticket.
- **Reflect.** In Hindsight mode an optional checkbox requests an additional [investigation suggestion](https://docs.hindsight.ai/api-reference/reflect/). This model output is separate from the rule-based decision. A service error is visible and never replaced by invented results.

The default mode uses local keyword matching. Remote retrieval can differ, especially if the model returns observations without source document IDs. Configure the URL only when the test service is ready. Use a new bank for a new demonstration.

## Verify

```sh
python -m unittest discover -s tests -v
```

The tests cover local persistence, guest expiry boundaries, build ordering, missing details, unrelated reports, review notes and the HTTP contract. The Hindsight tests use an in-process test server. They do not establish live model performance. For a live check use a new configured bank, repeat the walkthrough, and inspect the returned records and Hindsight operations.

| File | Role |
| --- | --- |
| [app.py](app.py) | Local server and request validation |
| [engine.py](engine.py) | Synthetic cases, decision rules and memory routing |
| [memory.py](memory.py) | SQLite and Hindsight adapters |
| [web](web) | Browser UI with report comparison and evidence |
| [tests/test_recur.py](tests/test_recur.py) | Automated verification |
| [tools/verify_preview.py](tools/verify_preview.py) | Optional check against the original public HTML |

### Original preview

Run `python tools/verify_preview.py` to download the publicly served page if it still matches the Vercel file identifier recorded on 17 December 2026. This optional command saves a matching file to `preview/index.html` and refuses to save a different response. It does not execute the page or replace the local implementation. A change to the live site or injected markup can cause a mismatch.
