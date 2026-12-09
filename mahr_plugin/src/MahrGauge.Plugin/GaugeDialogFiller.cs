using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Windows.Automation;

namespace MahrGauge.Plugin
{
    /// <summary>
    /// Fills PolyWorks' Gauge dialog ("Create Measured Component", opened by MEASURE OBJECT GAUGE) with a gauge
    /// value and presses Create, through Windows UI Automation: the controls are found by name and set
    /// directly, so the mouse position and keyboard focus do not matter.
    ///
    /// Layout seen in Inspector 2026 IR6: Name [edit], Measured value: Diameter [edit] (one edit per
    /// characteristic), Note [edit], Create / Close buttons. The measured-value edits are the edits between the
    /// Name edit and the Note edit; each value fills the next empty one, and Create is pressed when all are
    /// filled. PolyWorks then moves to the next selected object.
    ///
    /// Must NOT be called on the PolyWorks UI thread (UI Automation would wait for that same thread).
    /// </summary>
    public sealed class GaugeDialogFiller
    {
        public const string DialogTitle = "Create Measured Component";
        private readonly Action<string> _log;

        public GaugeDialogFiller(Action<string> log) { _log = log; }

        private static AutomationElement MainWindow()
        {
            IntPtr h = Process.GetCurrentProcess().MainWindowHandle;
            return h == IntPtr.Zero ? null : AutomationElement.FromHandle(h);
        }

        /// <summary>The element whose name is the dialog title (the Dialog Zone page), or null when not open.</summary>
        public AutomationElement FindDialog()
        {
            AutomationElement root = MainWindow();
            if (root == null) return null;
            var title = root.FindFirst(TreeScope.Descendants,
                new PropertyCondition(AutomationElement.NameProperty, DialogTitle));
            if (title == null) return null;
            // The title is usually a label; climb until the ancestor also holds the Create button.
            TreeWalker walker = TreeWalker.ControlViewWalker;
            AutomationElement e = title;
            for (int i = 0; i < 8 && e != null; i++)
            {
                if (FindButton(e, "Create") != null) return e;
                e = walker.GetParent(e);
            }
            return null;
        }

        private static AutomationElement FindButton(AutomationElement scope, string name) =>
            scope.FindFirst(TreeScope.Descendants, new AndCondition(
                new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Button),
                new PropertyCondition(AutomationElement.NameProperty, name)));

        private static List<AutomationElement> Edits(AutomationElement dialog) =>
            dialog.FindAll(TreeScope.Descendants,
                    new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Edit))
                .Cast<AutomationElement>()
                .Where(e => e.Current.IsEnabled && !e.Current.IsOffscreen)
                .OrderBy(e => e.Current.BoundingRectangle.Top)
                .ThenBy(e => e.Current.BoundingRectangle.Left)
                .ToList();

        private static string GetText(AutomationElement e) =>
            e.TryGetCurrentPattern(ValuePattern.Pattern, out object p) ? ((ValuePattern)p).Current.Value ?? string.Empty : string.Empty;

        /// <summary>
        /// Puts the value in the next empty measured-value field. Returns true when the value was used.
        /// <paramref name="created"/> tells whether Create was pressed (all fields filled).
        /// </summary>
        /// <summary>Name of the object the open Gauge dialog is measuring (its Name field), or null.</summary>
        public string CurrentObjectName()
        {
            AutomationElement dialog = FindDialog();
            if (dialog == null) return null;
            List<AutomationElement> edits = Edits(dialog);
            return edits.Count > 0 ? GetText(edits[0]).Trim() : null;
        }

        public bool Fill(double value, out bool created)
        {
            created = false;
            AutomationElement dialog = FindDialog();
            if (dialog == null)
            {
                _log("Gauge dialog \"" + DialogTitle + "\" is not open. Select the objects and start Gauge first.");
                return false;
            }
            string objectName = string.Empty;
            List<AutomationElement> edits = Edits(dialog);
            if (edits.Count < 2)
            {
                _log("Gauge dialog: found " + edits.Count + " edit field(s), expected Name + value(s) + Note. " + Describe(dialog));
                return false;
            }
            objectName = GetText(edits[0]);
            // Name first, Note last (when there are at least 3), values in between.
            List<AutomationElement> values = edits.Count >= 3 ? edits.GetRange(1, edits.Count - 2) : edits.GetRange(1, 1);
            AutomationElement target = values.FirstOrDefault(e => GetText(e).Trim().Length == 0);
            if (target == null)
            {
                _log("Gauge dialog: all value fields of " + objectName + " are already filled.");
                return false;
            }
            if (!target.TryGetCurrentPattern(ValuePattern.Pattern, out object vp))
            {
                _log("Gauge dialog: the value field cannot be set (no ValuePattern). " + Describe(dialog));
                return false;
            }
            string text = value.ToString("0.0####", CultureInfo.InvariantCulture);
            ((ValuePattern)vp).SetValue(text);
            _log("Gauge: " + objectName + " <- " + text);

            if (values.Any(e => GetText(e).Trim().Length == 0))
                return true;     // more characteristics to measure on this object

            AutomationElement create = FindButton(dialog, "Create");
            if (create == null || !create.TryGetCurrentPattern(InvokePattern.Pattern, out object ip))
            {
                _log("Gauge dialog: Create button not found. " + Describe(dialog));
                return true;
            }
            ((InvokePattern)ip).Invoke();
            created = true;
            _log("Gauge: Create pressed for " + objectName);
            return true;
        }

        /// <summary>One line per control of the dialog (type, name, value), for the log when something is not found.</summary>
        public string Describe(AutomationElement dialog = null)
        {
            dialog = dialog ?? FindDialog();
            if (dialog == null) return "(dialog not found)";
            var sb = new StringBuilder("Dialog controls:");
            foreach (AutomationElement e in dialog.FindAll(TreeScope.Descendants, Condition.TrueCondition))
            {
                AutomationElement.AutomationElementInformation c = e.Current;
                sb.Append(" | ").Append(c.ControlType.ProgrammaticName.Replace("ControlType.", string.Empty))
                  .Append(" \"").Append(c.Name).Append('"');
                string v = GetText(e);
                if (v.Length > 0) sb.Append(" = ").Append(v);
            }
            return sb.ToString();
        }
    }
}
