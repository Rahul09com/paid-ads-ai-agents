/**
 * Google Ads Script: Monthly budget pacing + daily anomaly alert
 * Author: Rahul Singh Rajput (Rahul09.com)
 *
 * What it does (runs inside your Google Ads account, no API keys needed):
 *   1. Month-to-date spend vs. your monthly budget, and the projected month-end spend
 *   2. Recommended daily spend for the rest of the month to land on budget
 *   3. Yesterday vs. the previous 7-day average per campaign: spend spikes,
 *      conversion drops and campaigns that spent with zero conversions
 *   4. Emails a summary (and logs it) when anything needs attention
 *
 * How to install:
 *   Google Ads > Tools > Bulk actions > Scripts > + New script > paste this file >
 *   set CONFIG below > Authorize > Preview > Save > Frequency: Daily (e.g. 9 AM).
 *
 * It only READS data and sends an email. It never changes bids, budgets or campaigns.
 */

var CONFIG = {
  EMAILS: 'you@example.com',        // comma-separated recipients
  MONTHLY_BUDGET: 100000,           // account monthly budget in account currency
  PACING_TOLERANCE: 0.10,           // alert when projected spend is >10% over/under budget
  SPIKE_MULTIPLIER: 1.5,            // yesterday spend > 1.5x the 7-day daily average = spike
  CONV_DROP: 0.5,                   // yesterday conversions < 50% of the 7-day average = drop
  MIN_SPEND_FOR_ALERT: 500,         // ignore campaigns that spent less than this yesterday
  ALWAYS_EMAIL: false               // true = email every day, false = only when there are alerts
};

function main() {
  var account = AdsApp.currentAccount();
  var tz = account.getTimeZone();
  var cur = account.getCurrencyCode();
  var now = new Date();
  var dayOfMonth = parseInt(Utilities.formatDate(now, tz, 'd'), 10);
  var year = parseInt(Utilities.formatDate(now, tz, 'yyyy'), 10);
  var month = parseInt(Utilities.formatDate(now, tz, 'M'), 10);
  var daysInMonth = new Date(year, month, 0).getDate();
  var daysElapsed = Math.max(1, dayOfMonth - 1);        // full days so far (today is partial)
  var daysLeft = daysInMonth - daysElapsed;

  // ---- 1. Month-to-date pacing (full days only: this month up to yesterday)
  var mtd = 0;
  if (dayOfMonth > 1) {
    var start = Utilities.formatDate(now, tz, 'yyyy-MM') + '-01';
    var end = Utilities.formatDate(new Date(now.getTime() - 24 * 3600 * 1000), tz, 'yyyy-MM-dd');
    var mtdRows = AdsApp.report(
      "SELECT metrics.cost_micros FROM customer WHERE segments.date BETWEEN '" + start + "' AND '" + end + "'").rows();
    while (mtdRows.hasNext()) {
      mtd += micros(mtdRows.next()['metrics.cost_micros']);
    }
  }
  var projected = mtd / daysElapsed * daysInMonth;
  var remaining = CONFIG.MONTHLY_BUDGET - mtd;
  var recommendedDaily = daysLeft > 0 ? remaining / daysLeft : 0;
  var pacingRatio = CONFIG.MONTHLY_BUDGET ? projected / CONFIG.MONTHLY_BUDGET : 0;

  var alerts = [];
  if (dayOfMonth > 3 && Math.abs(pacingRatio - 1) > CONFIG.PACING_TOLERANCE) {
    alerts.push((pacingRatio > 1 ? 'OVERSPENDING' : 'UNDERSPENDING') + ': projected ' +
      money(projected, cur) + ' vs budget ' + money(CONFIG.MONTHLY_BUDGET, cur) +
      ' (' + Math.round(pacingRatio * 100) + '%). Recommended daily spend from today: ' +
      money(Math.max(0, recommendedDaily), cur) + '.');
  }

  // ---- 2. Yesterday vs previous 7 days, per campaign
  var yesterday = campaignStats('YESTERDAY');
  var last7 = campaignStats('LAST_7_DAYS');            // includes yesterday
  var lines = [];
  for (var name in yesterday) {
    var y = yesterday[name];
    var w = last7[name] || {cost: 0, conv: 0, clicks: 0};
    var prevDays = 6;
    var avgCost = Math.max(0, (w.cost - y.cost) / prevDays);
    var avgConv = Math.max(0, (w.conv - y.conv) / prevDays);
    if (y.cost < CONFIG.MIN_SPEND_FOR_ALERT) continue;
    if (avgCost > 0 && y.cost > avgCost * CONFIG.SPIKE_MULTIPLIER) {
      lines.push('SPEND SPIKE - ' + name + ': ' + money(y.cost, cur) + ' yesterday vs ' +
        money(avgCost, cur) + '/day average.');
    }
    if (avgConv >= 1 && y.conv < avgConv * CONFIG.CONV_DROP) {
      lines.push('CONVERSION DROP - ' + name + ': ' + y.conv.toFixed(1) + ' yesterday vs ' +
        avgConv.toFixed(1) + '/day average. Check tracking, landing page and search terms.');
    }
    if (y.conv === 0 && avgConv >= 1) {
      lines.push('ZERO CONVERSIONS - ' + name + ' spent ' + money(y.cost, cur) +
        ' yesterday with no conversions.');
    }
  }
  alerts = alerts.concat(lines);

  // ---- 3. Report
  var body = [
    'Account: ' + account.getName() + ' (' + account.getCustomerId() + ')',
    'Date: ' + Utilities.formatDate(now, tz, 'yyyy-MM-dd'),
    '',
    'BUDGET PACING',
    'Month-to-date spend (to yesterday): ' + money(mtd, cur),
    'Monthly budget: ' + money(CONFIG.MONTHLY_BUDGET, cur),
    'Projected month-end: ' + money(projected, cur) + ' (' + Math.round(pacingRatio * 100) + '% of budget)',
    'Remaining budget: ' + money(remaining, cur) + ' over ' + daysLeft + ' days',
    'Recommended daily spend: ' + money(Math.max(0, recommendedDaily), cur),
    '',
    'ALERTS (' + alerts.length + ')'
  ].concat(alerts.length ? alerts : ['None - all campaigns within normal range.']).join('\n');

  Logger.log(body);
  if (alerts.length || CONFIG.ALWAYS_EMAIL) {
    MailApp.sendEmail(CONFIG.EMAILS,
      (alerts.length ? '[' + alerts.length + ' alerts] ' : '') + 'Google Ads pacing - ' + account.getName(),
      body);
  }
}

function campaignStats(range) {
  var out = {};
  var rows = AdsApp.report(
    'SELECT campaign.name, metrics.cost_micros, metrics.conversions, metrics.clicks ' +
    "FROM campaign WHERE campaign.status = 'ENABLED' AND segments.date DURING " + range).rows();
  while (rows.hasNext()) {
    var r = rows.next();
    var n = r['campaign.name'];
    if (!out[n]) out[n] = {cost: 0, conv: 0, clicks: 0};
    out[n].cost += micros(r['metrics.cost_micros']);
    out[n].conv += parseFloat(r['metrics.conversions']) || 0;
    out[n].clicks += parseInt(r['metrics.clicks'], 10) || 0;
  }
  return out;
}

function micros(v) {
  return (parseFloat(v) || 0) / 1000000;
}

function money(v, cur) {
  return cur + ' ' + (Math.round(v * 100) / 100).toLocaleString();
}
