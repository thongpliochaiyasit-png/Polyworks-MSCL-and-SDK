using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using IMInspectLib;

namespace MahrGauge.Plugin
{
    /// <summary>Runs MSCL commands in the PolyWorks|Inspector project that loaded the plug-in.</summary>
    public sealed class InspectorGateway
    {
        /// <summary>
        /// MSCL candidates that return the names of the objects selected in the tree view. The plug-in tries
        /// them in order and remembers the first one Inspector accepts (logged, so it can be pinned later).
        /// </summary>
        public static readonly string[] SelectedNameCommands =
        {
            "TREEVIEW OBJECT NAME SELECTED GET ( {0}, \"TreeView\" )",   // documented (IR6 command reference)
            "TREEVIEW OBJECT NAME SELECTED GET ( {0} )",
            "TREEVIEW OBJECT SELECTED NAME GET ( {0} )",
            "TREEVIEW FEATURE NAME SELECTED GET ( {0} )",
            "TREEVIEW OBJECT SELECTED GET ( {0} )",
        };

        private string _selectedCommand;

        private readonly IIMInspect _inspect;

        public InspectorGateway(IIMInspect inspect) { _inspect = inspect; }

        /// <summary>
        /// Runs a small MSCL script that fills the string variable <paramref name="variable"/> and returns its
        /// values, or null (with <paramref name="error"/>) when Inspector rejects the script.
        /// </summary>
        public IList<string> QueryStrings(string body, string variable, out string error)
        {
            error = null;
            if (_inspect == null) { error = "PolyWorks|Inspector is not available."; return null; }
            IIMInspectProject project = null;
            IIMCommandCenter cc = null;
            try
            {
                _inspect.ProjectGetCurrent(out project);
                if (project == null) { error = "No current Inspector project."; return null; }
                project.CommandCenterCreate(out cc);
                if (cc == null) { error = "Could not create a command center."; return null; }
                string script = "version \"7.0\"\r\nDECLARE " + variable + "\r\n" + body + "\r\n";
                int ret = cc.ScriptExecuteFromBuffer(script, string.Empty);
                if (cc.ReturnValueIsSuccess(ret) != 1)
                {
                    error = cc.ReturnValueGetAsString(ret);
                    return null;
                }
                var list = new List<string>();
                int n = cc.ScriptVariableGetNbValues(variable);
                for (int i = 1; i <= n; i++)
                {
                    cc.ScriptVariableGetValueAsString(variable, i, out string v);
                    if (!string.IsNullOrEmpty(v)) list.Add(v);
                }
                return list;
            }
            catch (COMException ex)
            {
                error = "COM error 0x" + ex.ErrorCode.ToString("X8");
                return null;
            }
            finally
            {
                if (cc != null) Marshal.ReleaseComObject(cc);
                if (project != null) Marshal.ReleaseComObject(project);
            }
        }

        /// <summary>Names of the objects selected in the tree view, in tree order; null if no command worked.</summary>
        public IList<string> SelectedObjectNames(Action<string> log)
        {
            IEnumerable<string> order = _selectedCommand != null ? new[] { _selectedCommand } : SelectedNameCommands;
            foreach (string fmt in order)
            {
                IList<string> names = QueryStrings(string.Format(fmt, "mahr_sel"), "mahr_sel", out string err);
                if (names != null)
                {
                    if (_selectedCommand == null) log?.Invoke("Selection command: " + string.Format(fmt, "names"));
                    _selectedCommand = fmt;
                    return names;
                }
                log?.Invoke("Not accepted: " + string.Format(fmt, "names") + (string.IsNullOrEmpty(err) ? string.Empty : "  -> " + err));
            }
            _selectedCommand = null;
            return null;
        }

        /// <summary>Executes one MSCL command. Returns null on success, otherwise the error text.</summary>
        public string Execute(string command)
        {
            if (_inspect == null)
                return "PolyWorks|Inspector is not available.";
            IIMInspectProject project = null;
            IIMCommandCenter cc = null;
            try
            {
                _inspect.ProjectGetCurrent(out project);
                if (project == null)
                    return "No current Inspector project.";
                project.CommandCenterCreate(out cc);
                if (cc == null)
                    return "Could not create a command center.";
                int ret = cc.CommandExecute(command);
                if (cc.ReturnValueIsSuccess(ret) == 1)
                    return null;
                string text = cc.ReturnValueGetAsString(ret);
                return string.IsNullOrEmpty(text) ? "Command failed (code " + ret + "): " + command : text;
            }
            catch (COMException ex)
            {
                return "COM error 0x" + ex.ErrorCode.ToString("X8") + ": " + command;
            }
            finally
            {
                if (cc != null) Marshal.ReleaseComObject(cc);
                if (project != null) Marshal.ReleaseComObject(project);
            }
        }
    }
}
