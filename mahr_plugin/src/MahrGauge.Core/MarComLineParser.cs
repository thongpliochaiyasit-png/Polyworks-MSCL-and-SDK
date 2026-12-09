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

        public static GaugeReading Parse(string line, DateTime timestamp) => Parse(line, timestamp, 0);

        /// <summary>
        /// Parses a line, also when it is a row of a delimited text file (';' or tab, or ',' when the line
        /// has no other separator), as MarCom may write to its "Text file" target, e.g.
        ///   "1;09.12.2026;12:00:01;2.73;mm"   "12:00:01\t2,73"   "No. 3, 2.73 mm"
        /// <paramref name="column"/> &gt; 0 takes that field (1 = first). 0 = automatic: the whole line if it
        /// is a value, otherwise the last field holding a decimal number (counters, dates and times are skipped),
        /// otherwise the last field holding a whole number. A "mm"/"in" field right after the value is used as unit.
        /// </summary>
        public static GaugeReading Parse(string line, DateTime timestamp, int column)
        {
            if (string.IsNullOrWhiteSpace(line))
                return null;
            string trimmed = line.Trim();
            if (column <= 0 && TryParse(trimmed, out double v0, out LengthUnit u0, out int? ch0))
                return new GaugeReading(v0, u0, ch0, trimmed, timestamp, 0);

            string[] fields = SplitFields(trimmed);
            if (fields.Length < 2 && column <= 1)
                return column == 1 && TryParse(trimmed, out double v1, out LengthUnit u1, out _)
                    ? new GaugeReading(v1, u1, null, trimmed, timestamp, 0) : null;

            int pick = -1;
            if (column > 0)
            {
                if (column <= fields.Length && TryParseField(fields[column - 1], out _, out _))
                    pick = column - 1;
            }
            else
            {
                for (int i = fields.Length - 1; i >= 0 && pick < 0; i--)
                    if (TryParseField(fields[i], out _, out _) && HasDecimalPart(fields[i]))
                        pick = i;
                for (int i = fields.Length - 1; i >= 0 && pick < 0; i--)
                    if (TryParseField(fields[i], out _, out _))
                        pick = i;
            }
            if (pick < 0)
                return null;

            TryParseField(fields[pick], out double v, out LengthUnit u);
            if (u == LengthUnit.Unknown && pick + 1 < fields.Length)
                u = UnitOf(fields[pick + 1]);
            // Instrument serial number: another field made only of digits (at least 4), e.g. "5.76\t4294967295".
            string serial = null;
            for (int i = 0; i < fields.Length; i++)
            {
                string f = fields[i].Trim();
                if (i != pick && f.Length >= 4 && SerialPattern.IsMatch(f))
                    serial = f;
            }
            return new GaugeReading(v, u, null, trimmed, timestamp, 0).WithSerial(serial);
        }

        private static readonly Regex SerialPattern = new Regex(@"^\d+$", RegexOptions.CultureInvariant);

        private static readonly Regex FieldPattern = new Regex(
            @"^\s*(?<sign>[+-])?\s*(?<num>\d+(?:[.,]\d+)?|[.,]\d+)\s*(?<unit>mm|inch|in|"")?\s*$",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant | RegexOptions.ExplicitCapture);

        /// <summary>One field: a signed number with an optional unit, nothing else (no channel prefix).</summary>
        private static bool TryParseField(string field, out double value, out LengthUnit unit)
        {
            value = 0;
            unit = LengthUnit.Unknown;
            Match m = FieldPattern.Match(field ?? string.Empty);
            if (!m.Success)
                return false;
            if (!double.TryParse(m.Groups["num"].Value.Replace(',', '.'), NumberStyles.AllowDecimalPoint, CultureInfo.InvariantCulture, out value))
                return false;
            if (m.Groups["sign"].Value == "-")
                value = -value;
            unit = UnitOf(m.Groups["unit"].Value);
            return true;
        }

        private static bool HasDecimalPart(string field) => field.IndexOf('.') >= 0 || field.IndexOf(',') >= 0;

        private static LengthUnit UnitOf(string text)
        {
            switch ((text ?? string.Empty).Trim().ToLowerInvariant())
            {
                case "mm": return LengthUnit.Millimeter;
                case "in": case "inch": case "\"": return LengthUnit.Inch;
                default: return LengthUnit.Unknown;
            }
        }

        private static string[] SplitFields(string line)
        {
            bool commaIsSeparator = line.IndexOf(',') >= 0 &&
                (CountOf(line, ',') >= 2 || line.IndexOf('.') >= 0 || line.IndexOf(' ') >= 0);
            char[] seps = line.IndexOf(';') >= 0 || line.IndexOf('\t') >= 0 ? new[] { ';', '\t' }
                : commaIsSeparator ? new[] { ',' }
                : new[] { ' ' };
            var parts = line.Split(seps, StringSplitOptions.None);
            for (int i = 0; i < parts.Length; i++)
                parts[i] = parts[i].Trim().Trim('"');
            return Array.FindAll(parts, f => f.Length > 0);
        }

        private static int CountOf(string s, char c)
        {
            int n = 0;
            foreach (char x in s) if (x == c) n++;
            return n;
        }
    }
}
