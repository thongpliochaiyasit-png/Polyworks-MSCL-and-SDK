using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;

namespace MahrGauge.Core
{
    /// <summary>
    /// Builds MSCL command text. Command forms are taken from the PolyWorks|Inspector Command Reference
    /// (msl/iminspect_CmdDesc.htm in this repository).
    /// </summary>
    public static class Mscl
    {
        /// <summary>Quotes an MSCL string. The reference documents no escape for '"', so such values are refused.</summary>
        public static string Quote(string s)
        {
            if (s == null)
                throw new ArgumentNullException(nameof(s));
            if (s.IndexOf('"') >= 0 || s.IndexOf('\r') >= 0 || s.IndexOf('\n') >= 0)
                throw new ArgumentException("MSCL strings cannot contain '\"' or line breaks: " + s);
            return "\"" + s + "\"";
        }

        public static string Number(double v)
        {
            if (double.IsNaN(v) || double.IsInfinity(v))
                throw new ArgumentException("Not a finite number.");
            return v.ToString("R", CultureInfo.InvariantCulture);
        }

        public static string StringArray(IEnumerable<string> items) =>
            "{ " + string.Join(", ", items.Select(Quote)) + " }";

        /// <summary>
        /// MEASURE CONTROL MEASURED ( array of strings, double, array of strings ):
        /// "Sets the measured value of the specified controls for the selected measurement objects".
        /// With no object names the current selection is used.
        /// </summary>
        public static string ControlMeasured(IEnumerable<string> controls, double value, IEnumerable<string> objects = null)
        {
            var ctrl = (controls ?? Enumerable.Empty<string>()).Where(c => !string.IsNullOrWhiteSpace(c)).ToList();
            if (ctrl.Count == 0)
                throw new ArgumentException("At least one control name is needed.");
            var objs = (objects ?? Enumerable.Empty<string>()).Where(o => !string.IsNullOrWhiteSpace(o)).ToList();
            var sb = new StringBuilder("MEASURE CONTROL MEASURED ( ");
            sb.Append(StringArray(ctrl)).Append(", ").Append(Number(value));
            if (objs.Count > 0)
                sb.Append(", ").Append(StringArray(objs));
            sb.Append(" )");
            return sb.ToString();
        }

        /// <summary>Splits "a; b;c" or "a,b" into names (for settings and the panel).</summary>
        public static IList<string> SplitNames(string text) =>
            (text ?? string.Empty)
                .Split(new[] { ';', ',', '|' }, StringSplitOptions.RemoveEmptyEntries)
                .Select(s => s.Trim())
                .Where(s => s.Length > 0)
                .ToList();
    }
}
