# Sending the results to a Google Sheet

This is optional. Without it, the program still works and your results are in `output.csv`.

There are two ways. Pick the one that matches where you run the program.

| Where you run it | What you need | Time |
|---|---|---|
| **Google Colab** (in your web browser) | A Google Sheet and one click on **Allow** | 2 minutes |
| **Your own computer** | A Google Sheet with a small script added to it | 10 minutes, once |

In both, new rows are **added at the bottom**. Rows already in the sheet are never changed or removed. A row counts as already there if its `message_id` is in the first column.

Use a new, empty sheet the first time. The program writes to the **first tab** only, and refuses if that tab holds something else.

---

## A. Google Colab

1. Go to [sheets.new](https://sheets.new) to make an empty sheet. Give it any name.
2. Look at its web address: `https://docs.google.com/spreadsheets/d/`**`this-long-code`**`/edit`. Copy the long code. This is the **sheet ID**.
3. Open the notebook `pehla_kadam_inbox.ipynb` in Colab and choose **Runtime → Run all**.
4. When Google asks to connect your Drive, click **Allow**.
5. Scroll to **Step 6**, paste the sheet ID into **SHEET_ID**, and press the play button of that step.
6. A Google sign-in popup appears. Choose the account that owns the sheet and click **Allow**.
7. You should see a line like *Added 200 rows to the sheet*.

There are no key files and nothing to set up in Google Cloud.

---

## B. Your own computer

You add a small script to your sheet. It gives the sheet a private web address that the program sends rows to.

### 1. Add the script to the sheet

1. Make an empty sheet at [sheets.new](https://sheets.new).
2. In the menu choose **Extensions → Apps Script**. A new tab opens.
3. Delete everything in the file shown there.
4. Open `apps_script/Code.gs` from the project folder, copy all of it, and paste it in.
5. Press the **Save** icon.

### 2. Choose a password

1. Make up a long password that you do not use anywhere else. This command creates one for you:

   ```powershell
   python -c "import secrets; print(secrets.token_urlsafe(24))"
   ```

2. In the Apps Script tab, click the gear icon (**Project Settings**).
3. At the bottom, under **Script properties**, click **Add script property**.
4. Property: `SHEET_TOKEN`. Value: your password. Click **Save script properties**.

### 3. Publish the script

1. Click **Deploy → New deployment**.
2. Click the gear next to **Select type** and choose **Web app**.
3. Set **Execute as** to **Me**.
4. Set **Who has access** to **Anyone**.
5. Click **Deploy**, then **Authorize access**, and choose your account.
6. Google may say it has not verified this app. That is because it is your own new script. Click **Advanced**, then **Go to (project name)**, then **Allow**.
7. Copy the **Web app URL**. It ends in `/exec`.

**About "Anyone":** anyone who has both the web address *and* the password can add rows to this sheet. They cannot read it. Keep both private. Work or school accounts sometimes hide the "Anyone" choice; use a personal Google account in that case.

### 4. Tell the program

In the project folder, open the file named `.env` (make a copy of `.env.example` and rename it if there is none). Add these two lines with your own values, and save:

```
SHEET_WEBHOOK_URL=paste-the-web-app-address-here
SHEET_TOKEN=paste-your-password-here
```

The `.env` file is private. Never send it to anyone or upload it.

### 5. Send

In the project folder, run:

```powershell
python run.py
```

The first time, every row in `output/output.csv` is sent. After that, only new ones. You should see *Sheet: added 200 rows*.

---

## If something goes wrong

The program never stops because of the sheet. It prints the reason, keeps `output.csv`, and tries again next time.

| You see | What to do |
|---|---|
| `Sheet: skipped (... not set in .env)` | Setup B step 4 is not done. If you do not want a sheet, ignore it. |
| `wrong token` | The password in `.env` and in Script properties are not the same. |
| `SHEET_TOKEN is not set in Script properties` | Do setup B step 2. |
| `did not reply like the script` or `error 401` / `403` / `404` | Check the web address ends in `/exec` and **Who has access** is **Anyone**. |
| `the first tab has other data in it` | Use a new, empty sheet. |
| Colab: `The sheet was NOT updated` | Check the sheet ID, and that you signed in with an account that can edit the sheet. |

## Good to know

- **If you change the script**, publish the change: **Deploy → Manage deployments → pencil icon → Version: New version → Deploy**. Without this, the old script keeps running.
- **To switch the web address off**: **Deploy → Manage deployments → Archive**.
- **If you emptied the sheet and want all rows again** (computer setup), delete `output/sheet_pushed.json` and run again.
- Running with `--full` rewrites `output.csv` but does not change rows already in the sheet.
