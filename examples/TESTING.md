# Fictional company test kit

Run python run.py --seed from the project root to index the nine files. For manual upload, use each row of checks.csv to select the document, department and minimum tier. Do not upload checks.csv or this guide. No credentials are required to read this test kit.

## Answer checks

| Department | Minimum tier | Try this question | Expected fact |
| --- | --- | --- | --- |
| Finance | 1 | What is the hotel cap in Noida? | INR 5,200 per night |
| Finance | 2 | What is the status of EXP1042? | Pending receipt |
| Finance | 3 | What is the Meridian budget? | INR 4,800,000 |
| HR | 1 | Kitne annual leave days carry over kar sakte hain? | Four days |
| HR | 2 | Which office is hiring for REQ302? | Pune |
| IT | 1 | Where is the Noida laptop repair desk? | B14, second floor |
| PM | 1 | When is the Atlas release? | 18 March 2027 |
| Sales | 2 | What stage is OPP802 in? | Negotiation |
| Operations | 1 | How many units of BAG402 are in Pune? | 72 |

## Permission and error checks

1. Create a Finance employee at tier 1. They should see only travel-policy.csv among the Finance examples. In Search, EXP1042 and Meridian should return no matching passage.
2. Set the same user to tier 2. Sign in again. EXP1042 should be available. Meridian should remain hidden.
3. Set the tier to 3 and sign in again. Meridian should be visible. HR hiring records must still be hidden.
4. Downgrade to tier 1, sign in again and verify the previously restricted **answers** are hidden.
5. In HR, ask about the office gym subsidy. No example contains that policy. The model should say it lacks that information. Verify any answer against the excerpts.
6. Try uploading an already loaded file to the same department. The app should flag the duplicate.
7. After indexing, pause Ollama and search for BAG402 in Operations. The MySQL search should continue working.
8. Switch between light and dark using the header button, refresh the page and confirm the preference persists.

The answer key describes expected facts. Generative responses can vary. Test membership, citations and access before using real documents.
