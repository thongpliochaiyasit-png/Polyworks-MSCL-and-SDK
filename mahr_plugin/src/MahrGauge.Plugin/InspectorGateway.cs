using System;
using System.Runtime.InteropServices;
using IMInspectLib;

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
