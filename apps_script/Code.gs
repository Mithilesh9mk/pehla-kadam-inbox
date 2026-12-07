/**
 * Receives rows from src/sheets.py and adds them to the FIRST TAB of this spreadsheet.
 * Append only: rows already in the sheet are never changed or removed.
 *
 * The password is NOT written here. Add it under
 * Project Settings > Script properties, with the name SHEET_TOKEN.
 * Full setup steps: docs/sheet_setup.md
 */
var COLUMNS = ['message_id', 'intent', 'draft_reply'];

function doPost(e) {
  var lock = LockService.getScriptLock();
  try {
    var body = JSON.parse(e.postData.contents);
    var secret = PropertiesService.getScriptProperties().getProperty('SHEET_TOKEN');
    if (!secret) return reply({ok: false, error: 'SHEET_TOKEN is not set in Script properties'});
    if (body.token !== secret) return reply({ok: false, error: 'wrong token'});
    if (!Array.isArray(body.rows)) return reply({ok: false, error: 'rows must be a list'});

    lock.waitLock(30000); // two runs at the same moment must not add the same row twice
    var sheet = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
    var last = sheet.getLastRow();
    var present = Object.create(null);
    if (last > 0) {
      var header = sheet.getRange(1, 1, 1, COLUMNS.length).getValues()[0];
      if (header.join() !== COLUMNS.join()) {
        return reply({ok: false, error: 'the first tab has other data in it, use an empty tab'});
      }
      sheet.getRange(1, 1, last, 1).getValues().forEach(function (cell) {
        present[String(cell[0])] = true;
      });
    }

    var values = [];
    var skipped = 0;
    body.rows.forEach(function (row) {
      var id = String(row.message_id || '');
      if (!id || present[id]) {
        skipped++;
        return;
      }
      present[id] = true;
      values.push(COLUMNS.map(function (name) { return asText(row[name]); }));
    });
    var appended = values.length;
    if (last === 0) values.unshift(COLUMNS);

    if (values.length) {
      var missing = last + values.length - sheet.getMaxRows();
      if (missing > 0) sheet.insertRowsAfter(sheet.getMaxRows(), missing);
      sheet.getRange(last + 1, 1, values.length, COLUMNS.length).setNumberFormat('@').setValues(values);
      SpreadsheetApp.flush();
    }
    return reply({ok: true, appended: appended, skipped: skipped});
  } catch (error) {
    return reply({ok: false, error: String(error)});
  } finally {
    if (lock.hasLock()) lock.releaseLock();
  }
}

/** Stop a value such as "=1+1" being run as a formula. */
function asText(value) {
  var text = value === undefined || value === null ? '' : String(value);
  return /^[=+]/.test(text) ? "'" + text : text;
}

function reply(result) {
  return ContentService.createTextOutput(JSON.stringify(result))
    .setMimeType(ContentService.MimeType.JSON);
}
