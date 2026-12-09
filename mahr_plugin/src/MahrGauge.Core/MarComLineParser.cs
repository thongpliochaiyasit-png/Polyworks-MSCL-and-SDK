using System;
using System.Globalization;
using System.Text.RegularExpressions;

namespace MahrGauge.Core
{
    /// <summary>
    /// Parses one text line sent by MarCom Professional ("Virtual Interface Box" or "Text file" target)
    /// or by a Mahr gauge on a serial cable.
    ///
    /// The exact MarCom string is not published, so the parser is deliberately tolerant:
    ///   "6.97"            -> 6.97
    ///   "+0006.970 mm"    -> 6.97 mm
    ///   "01+0006.97"      -> channel 1, 6.97
    ///   "01: -6,97 mm"    -> channel 1, -6.97 mm (decimal comma)
    ///   "A01 +6.970 in"   -> channel 1, 6.97 in
    /// Anything that is not a single number (with an optional channel prefix and unit) is rejected,
    /// so error strings such as "Err 3" or "----" never become a measured value.
    /// </summary>
    public static class MarComLineParser
    {
        // channel: 1-3 digits, either followed by a separator or directly by the sign of the value.
        private static readonly Regex Pattern = new Regex(
            @"^\s*" +
            @"(?:[A-Za-z]{0,3}\s*(?:(?<ch>\d{1,3})\s*[:;=\t]\s*|(?<ch>\d{1,3})\s+(?=[+-]?\s*\d)|(?<ch>\d{1,3})(?=[+-])))?" +
            @"(?<sign>[+-])?\s*(?<num>\d+(?:[.,]\d+)?|[.,]\d+)" +
            @"\s*(?<unit>mm|inch|in|"")?\s*$",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant | RegexOptions.ExplicitCapture);

        public static bool TryParse(string line, out double value, out LengthUnit unit, out int? channel)
        {
            value = 0;
            unit = LengthUnit.Unknown;
            channel = null;
            if (string.IsNullOrWhiteSpace(line))
                return false;

            string s = line.Trim().Trim('\0', '\u0002', '\u0003');   // STX/ETX framing, if any
            Match m = Pattern.Match(s);
            if (!m.Success)
                return false;

            string num = m.Groups["num"].Value.Replace(',', '.');
            if (!double.TryParse(num, NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out double v))
                return false;
            if (m.Groups["sign"].Value == "-")
                v = -v;

            if (m.Groups["ch"].Success)
                channel = int.Parse(m.Groups["ch"].Value, CultureInfo.InvariantCulture);

            string u = m.Groups["unit"].Value.ToLowerInvariant();
            unit = u == "mm" ? LengthUnit.Millimeter
                 : (u == "in" || u == "inch" || u == "\"") ? LengthUnit.Inch
                 : LengthUnit.Unknown;
            value = v;
            return true;
        }

        public static GaugeReading Parse(string line, DateTime timestamp)
        {
            if (!TryParse(line, out double v, out LengthUnit u, out int? ch))
                return null;
            return new GaugeReading(v, u, ch, line.Trim(), timestamp, 0);
        }
    }
}
