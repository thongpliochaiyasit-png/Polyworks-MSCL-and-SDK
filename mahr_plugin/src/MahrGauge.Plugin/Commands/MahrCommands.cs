using System;
using System.Collections.Generic;
using System.Linq;
using System.Runtime.InteropServices;
using MahrGauge.Core;
using IMPluginLib;

namespace MahrGauge.Plugin.Commands
{
    // MSCL commands added to PolyWorks|Inspector by the plug-in. Names and arguments follow the style of the
    // built-in GAUGE DEVICE MITUTOYO UWAVE / SYLVAC_FOWLER commands so macros read the same way.

    /// <summary>MAHR CONNECT ( string ) — "On", "Off", "Toggle"</summary>
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class ConnectCommand : PluginCommand
    {
        public ConnectCommand(MahrGaugePlugin p) : base(p) { }
        public override string Name => "MAHR CONNECT";
        public override string Description => "Connects to or disconnects from the Mahr gauge (MarCom)";
        public override IList<ParamSpec> Parameters { get; } = new[]
        {
            ParamSpec.In("Connection state", EParameterType.E_PARAM_TYPE_STRING, "\"On\", \"Off\", \"Toggle\"", "Toggle"),
        };

        internal override ECommandReturnCodes Run(CommandArgs args)
        {
            string state = (args.GetString(0, "Toggle") ?? "Toggle").Trim();
            bool want;
            if (state.Equals("On", StringComparison.OrdinalIgnoreCase)) want = true;
            else if (state.Equals("Off", StringComparison.OrdinalIgnoreCase)) want = false;
            else if (state.Equals("Toggle", StringComparison.OrdinalIgnoreCase)) want = !Plugin.Hub.IsConnected;
            else return ECommandReturnCodes.E_CMD_ARG_INVALID_STRING;
            return Plugin.SetConnected(want) ? ECommandReturnCodes.E_CMD_SUCCEEDED : ECommandReturnCodes.E_CMD_FAILED;
        }
    }

    /// <summary>MAHR CONNECT GET ( out string )</summary>
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class ConnectGetCommand : PluginCommand
    {
        public ConnectGetCommand(MahrGaugePlugin p) : base(p) { }
        public override string Name => "MAHR CONNECT GET";
        public override string Description => "Gets the connection state of the Mahr gauge";
        public override IList<ParamSpec> Parameters { get; } = new[]
        {
            ParamSpec.Out("Connection state", EParameterType.E_PARAM_TYPE_STRING, "\"On\", \"Off\""),
        };

        internal override ECommandReturnCodes Run(CommandArgs args) =>
            args.SetString(0, Plugin.Hub.IsConnected ? "On" : "Off")
                ? ECommandReturnCodes.E_CMD_SUCCEEDED : ECommandReturnCodes.E_CMD_FAILED;
    }

    /// <summary>MAHR MEASURE ( out double, integer ) — waits for the next value (press DATA on the gauge).</summary>
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class MeasureCommand : PluginCommand
    {
        public MeasureCommand(MahrGaugePlugin p) : base(p) { }
        public override string Name => "MAHR MEASURE";
        public override string Description => "Pauses the macro until the Mahr gauge sends a new value, and returns it";
        public override string Note =>
            "The value is converted to the project units. If a request string is set in the plug-in settings, " +
            "it is sent to the gauge first. Fails if no value arrives before the timeout.";
        public override IList<ParamSpec> Parameters { get; } = new[]
        {
            ParamSpec.Out("Measured value, in project units", EParameterType.E_PARAM_TYPE_DOUBLE),
            ParamSpec.In("Timeout period (ms); 0 = use the plug-in setting", EParameterType.E_PARAM_TYPE_INTEGER, "0 or greater", 0),
        };

        internal override ECommandReturnCodes Run(CommandArgs args)
        {
            int timeout = args.GetInt(1, 0);
            if (timeout < 0) return ECommandReturnCodes.E_CMD_ARG_OUT_OF_RANGE;
            double? v = Plugin.WaitForValue(timeout);
            if (!v.HasValue) return ECommandReturnCodes.E_CMD_CANCELLED;
            return args.SetDouble(0, v.Value) ? ECommandReturnCodes.E_CMD_SUCCEEDED : ECommandReturnCodes.E_CMD_FAILED;
        }
    }

    /// <summary>MAHR MEASURE TRIGGER — sends the request string (if any) without waiting.</summary>
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class MeasureTriggerCommand : PluginCommand
    {
        public MeasureTriggerCommand(MahrGaugePlugin p) : base(p) { }
        public override string Name => "MAHR MEASURE TRIGGER";
        public override string Description => "Asks the Mahr gauge for a value (sends the request string set in the plug-in settings)";

        internal override ECommandReturnCodes Run(CommandArgs args)
        {
            if (!Plugin.Hub.IsConnected) return ECommandReturnCodes.E_CMD_FAILED;
            Plugin.Hub.Source.RequestValue();
            return ECommandReturnCodes.E_CMD_SUCCEEDED;
        }
    }

    /// <summary>MAHR MEASURE VALUES GET ( out double ) — last value received.</summary>
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class MeasureValuesGetCommand : PluginCommand
    {
        public MeasureValuesGetCommand(MahrGaugePlugin p) : base(p) { }
        public override string Name => "MAHR MEASURE VALUES GET";
        public override string Description => "Gets the last value received from the Mahr gauge, in project units";
        public override IList<ParamSpec> Parameters { get; } = new[]
        {
            ParamSpec.Out("Last measured value, in project units", EParameterType.E_PARAM_TYPE_DOUBLE),
        };

        internal override ECommandReturnCodes Run(CommandArgs args)
        {
            GaugeReading r = Plugin.Hub.Last;
            if (r == null) return ECommandReturnCodes.E_CMD_FAILED;
            return args.SetDouble(0, Plugin.ToProjectUnits(r)) ? ECommandReturnCodes.E_CMD_SUCCEEDED : ECommandReturnCodes.E_CMD_FAILED;
        }
    }

    /// <summary>
    /// MAHR MEASURE CONTROL ( string, string, integer ) — waits for the next value and writes it as the
    /// measured value of a control with MEASURE CONTROL MEASURED.
    /// </summary>
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class MeasureControlCommand : PluginCommand
    {
        public MeasureControlCommand(MahrGaugePlugin p) : base(p) { }
        public override string Name => "MAHR MEASURE CONTROL";
        public override string Description => "Waits for the next Mahr gauge value and sets it as the measured value of a control";
        public override string Note =>
            "Uses MEASURE CONTROL MEASURED. Separate several control or object names with ';'. " +
            "An empty object name uses the current selection; an empty control name uses the plug-in setting.";
        public override IList<ParamSpec> Parameters { get; } = new[]
        {
            ParamSpec.In("Control name(s)", EParameterType.E_PARAM_TYPE_STRING, null, string.Empty),
            ParamSpec.In("Object name(s); empty = selected objects", EParameterType.E_PARAM_TYPE_STRING, null, string.Empty),
            ParamSpec.In("Timeout period (ms); 0 = use the plug-in setting", EParameterType.E_PARAM_TYPE_INTEGER, "0 or greater", 0),
        };

        internal override ECommandReturnCodes Run(CommandArgs args)
        {
            string controls = args.GetString(0, string.Empty);
            if (string.IsNullOrWhiteSpace(controls)) controls = Plugin.Settings.DefaultControl;
            IList<string> ctrl = Mscl.SplitNames(controls);
            if (ctrl.Count == 0) return ECommandReturnCodes.E_CMD_ARG_INVALID_STRING;
            IList<string> objs = Mscl.SplitNames(args.GetString(1, string.Empty));
            int timeout = args.GetInt(2, 0);
            if (timeout < 0) return ECommandReturnCodes.E_CMD_ARG_OUT_OF_RANGE;

            double? v = Plugin.WaitForValue(timeout);
            if (!v.HasValue) return ECommandReturnCodes.E_CMD_CANCELLED;
            return Plugin.ApplyToControl(ctrl, v.Value, objs) ? ECommandReturnCodes.E_CMD_SUCCEEDED : ECommandReturnCodes.E_CMD_FAILED;
        }
    }

    /// <summary>MAHR MEASURE SEQUENCE — one gauge value per object, in order (selection or listed objects).</summary>
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class MeasureSequenceCommand : PluginCommand
    {
        public MeasureSequenceCommand(MahrGaugePlugin p) : base(p) { }
        public override string Name => "MAHR MEASURE SEQUENCE";
        public override string Description => "Waits for one Mahr gauge value per object and sets it as the measured value of the control of each object, in order";
        public override string Note =>
            "Separate object names with ';'. An empty object list uses the objects selected in the tree view. " +
            "Press Esc to stop; objects done so far keep their values.";
        public override IList<ParamSpec> Parameters { get; } = new[]
        {
            ParamSpec.In("Control name(s)", EParameterType.E_PARAM_TYPE_STRING, null, string.Empty),
            ParamSpec.In("Object names in order; empty = selected objects", EParameterType.E_PARAM_TYPE_STRING, null, string.Empty),
            ParamSpec.In("Timeout period per object (ms); 0 = use the plug-in setting", EParameterType.E_PARAM_TYPE_INTEGER, "0 or greater", 0),
        };

        internal override ECommandReturnCodes Run(CommandArgs args)
        {
            string controls = args.GetString(0, string.Empty);
            if (string.IsNullOrWhiteSpace(controls)) controls = Plugin.Settings.DefaultControl;
            IList<string> ctrl = Mscl.SplitNames(controls);
            if (ctrl.Count == 0) return ECommandReturnCodes.E_CMD_ARG_INVALID_STRING;
            int timeout = args.GetInt(2, 0);
            if (timeout < 0) return ECommandReturnCodes.E_CMD_ARG_OUT_OF_RANGE;
            IList<string> objs = Mscl.SplitNames(args.GetString(1, string.Empty));
            if (objs.Count == 0) objs = Plugin.TargetObjects();
            if (objs == null || objs.Count == 0)
            {
                Plugin.Log.Write("MAHR MEASURE SEQUENCE: no objects (select them or list them).");
                return ECommandReturnCodes.E_CMD_FAILED;
            }
            Plugin.Sequence.Start(objs);
            Plugin.ShowPanel();
            while (!Plugin.Sequence.IsDone)
            {
                Plugin.Log.Write(Plugin.Sequence.Describe() + "  - press DATA");
                Plugin.RefreshPanelSequence();
                double? v = Plugin.WaitForValue(timeout);
                if (!v.HasValue) return ECommandReturnCodes.E_CMD_CANCELLED;
                if (!Plugin.ApplyToControl(ctrl, v.Value, new[] { Plugin.Sequence.Current }))
                    return ECommandReturnCodes.E_CMD_FAILED;
                Plugin.Sequence.Next();
            }
            Plugin.Log.Write(Plugin.Sequence.Describe());
            Plugin.RefreshPanelSequence();
            return ECommandReturnCodes.E_CMD_SUCCEEDED;
        }
    }

    /// <summary>MAHR PANEL — opens the panel (also a menu item).</summary>
    [ComVisible(true), ClassInterface(ClassInterfaceType.None)]
    public sealed class PanelCommand : PluginCommand
    {
        public PanelCommand(MahrGaugePlugin p) : base(p) { }
        public override string Name => "MAHR PANEL";
        public override string Description => "Opens the Mahr gauge panel (live value, settings, send value to selected objects)";
        public override string MenuPath => MahrGaugePlugin.MenuPath;

        internal override ECommandReturnCodes Run(CommandArgs args)
        {
            Plugin.ShowPanel();
            return ECommandReturnCodes.E_CMD_SUCCEEDED;
        }
    }
}
