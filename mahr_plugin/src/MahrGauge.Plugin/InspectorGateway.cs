using System;
using System.Runtime.InteropServices;
using MahrGauge.Plugin.Interop;

namespace MahrGauge.Plugin
{
    /// <summary>Runs MSCL commands in the PolyWorks|Inspector project that loaded the plug-in.</summary>
    public sealed class InspectorGateway
    {
        private readonly IIMInspect _inspect;

        public InspectorGateway(IIMInspect inspect) { _inspect = inspect; }

        /// <summary>Executes one MSCL command. Returns null on success, otherwise the error text.</summary>
        public string Execute(string command)
        {
            if (_inspect == null)
                return "PolyWorks|Inspector is not available.";
            IIMInspectProject project = null;
            IIMCommandCenter cc = null;
            try
            {
                if (_inspect.ProjectGetCurrent(out project) != HResult.S_OK || project == null)
                    return "No current Inspector project.";
                if (project.CommandCenterCreate(out cc) != HResult.S_OK || cc == null)
                    return "Could not create a command center.";
                if (cc.CommandExecute(command, out int ret) != HResult.S_OK)
                    return "CommandExecute failed: " + command;
                cc.ReturnValueIsSuccess(ret, out int ok);
                if (ok == 1)
                    return null;
                cc.ReturnValueGetAsString(ret, out string text);
                return string.IsNullOrEmpty(text) ? "Command failed (code " + ret + "): " + command : text;
            }
            finally
            {
                if (cc != null) Marshal.ReleaseComObject(cc);
                if (project != null) Marshal.ReleaseComObject(project);
            }
        }
    }
}
