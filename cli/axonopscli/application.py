import argparse
import json
import os
import sys
from typing import Sequence

from .axonops import AxonOps
from .components.alerts import AlertsExporter
from .components.dashboard import Dashboard
from .components.repair import AdaptiveRepair
from .components.scheduled_repair import ScheduledRepair
from .components.silence import Silence
from .utils import remove_not_alphanumeric

# argparse.Namespace attributes that must never be printed, even in verbose
# mode — they contain live credentials.
_SENSITIVE_ARG_KEYS = frozenset({"token", "password"})


def _scrubbed_args(args: argparse.Namespace) -> dict:
    """Return a dict of argparse attrs with sensitive values masked."""
    return {
        k: ("***" if v else v) if k in _SENSITIVE_ARG_KEYS else v
        for k, v in vars(args).items()
    }


class Application:

    def __init__(self):
        """
        This object represents the main application
        """
        self.axonops = None
        # the option taken from the files and argv parameter
        # self.options:dict[str, str] = {}

    def get_axonops(self, args):
        if self.axonops is None:
            self.axonops = AxonOps(args.org,
                                   api_token=args.token,
                                   base_url=args.url,
                                   username=args.username,
                                   password=args.password,
                                   cluster_type=args.cluster_type,
                                   verbose=args.v)
        return self.axonops

    def run(self, argv: Sequence):

        parser = argparse.ArgumentParser(description='AxonOps CLI')

        parser.add_argument('--org', type=str, required=False, default=os.getenv('AXONOPS_ORG'),
                            help='Name of your organisation')
        parser.add_argument('--cluster', type=str, required=False, default=os.getenv('AXONOPS_CLUSTER'),
                            help='Name of your cluster')
        parser.add_argument('--cluster-type', type=str, required=False,
                            choices=['cassandra', 'dse', 'kafka'],
                            default=os.getenv('AXONOPS_CLUSTER_TYPE', 'cassandra'),
                            help='Type of your cluster: cassandra (default), dse, or kafka')
        parser.add_argument('--token', type=str, required=False, default=os.getenv('AXONOPS_TOKEN'),
                            help='AUTH_TOKEN used to authenticate with the API in SaaS')
        parser.add_argument('--username', type=str, required=False, default=os.getenv('AXONOPS_USERNAME'),
                            help='Username used for AxonOps Self-Hosted when authentication is enabled')
        parser.add_argument('--password', type=str, required=False, default=os.getenv('AXONOPS_PASSWORD'),
                            help='Password used for AxonOps Self-Hosted when authentication is enabled')
        parser.add_argument('--url', type=str, default=os.getenv('AXONOPS_URL'),
                            help='Specify the AxonOps URL if not using the AxonOps Cloud environment')

        parser.add_argument("-v", action='count', default=0, help="Verbosity")

        commands_subparser = parser.add_subparsers(help="commands")

        health_parser = commands_subparser.add_parser("health",
                                                     help="Report the health of the clusters in the AxonOps environment")
        health_parser.set_defaults(func=self.run_health)

        health_parser.add_argument('--show-healthy', action='store_true',
                                   help='Also list the healthy clusters and the nodes of the current cluster')

        health_parser.add_argument('--show-orgs', action='store_true',
                                   help='Also list the organisations visible to the current credentials')

        adaptive_repair_parser = commands_subparser.add_parser(
            "repair", aliases=['adaptiverepair'],
            help="Manage the Adaptive Repair in AxonOps")
        adaptive_repair_parser.set_defaults(func=self.run_adaptive_repair)

        adaptive_repair_parser.add_argument('--enabled', action='store_true',
                                            help='Enables AxonOps Adaptive Repair')

        adaptive_repair_parser.add_argument('--disabled', action='store_true',
                                            help='Disable AxonOps Adaptive Repair')

        adaptive_repair_parser.add_argument('--gcgrace', type=int, required=False,
                                            help='GG Grace Threshold in Seconds')

        adaptive_repair_parser.add_argument('--tableparallelism', type=int, required=False,
                                            help='Concurrent Repair Processes')

        adaptive_repair_parser.add_argument('--maxsegmentspertable', type=int, required=False,
                                            help='Max Segments per Table')

        adaptive_repair_parser.add_argument('--segmentretries', type=int, required=False,
                                            help='Segment Retries')

        adaptive_repair_parser.add_argument('--excludedtables', type=str, required=False,
                                            help='Comma-separated list of table excluded from the Adapted Repair')

        adaptive_repair_parser.add_argument('--excludetwcstables', type=str, required=False,
                                            help='Exclude TWCS tables from the Adaptive Repair. true/false default true')

        adaptive_repair_parser.add_argument('--segmenttargetsizemb', type=int, required=False,
                                            help='Segment Target Size in MB')

        adaptive_repair_parser.add_argument('--segmenttimeout', type=str, required=False,
                                            help='Segment Timeout. Integer number followed by one of "s, m, h, d, w, M, y"')

        scheduledrepair_parser = commands_subparser.add_parser(
            "scheduledrepair",
            help="Manage the Scheduled Repair in AxonOps")
        scheduledrepair_parser.set_defaults(func=self.run_scheduled_repair)

        scheduledrepair_parser.add_argument('--keyspace', type=str, required=False,
                                            help='Keyspace to repair. If empty, all keyspaces are repaired')
        scheduledrepair_parser.add_argument('--tables', type=str, required=False,
                                            help='Comma-separated list of tables to repair in the selected keyspace. If empty, all tables are repaired')
        scheduledrepair_parser.add_argument('--excludedtables', type=str, required=False,
                                            help='Comma-separated list of tables to exclude from repair')
        scheduledrepair_parser.add_argument('--nodes', type=str, required=False,
                                            help='Comma-separated list of nodes to repair')
        scheduledrepair_parser.add_argument('--segmentspernode', type=int, required=False,
                                            help='Number of segments per node')
        scheduledrepair_parser.add_argument('--segmented', action='store_true',
                                            help='Enable segmented repair')
        scheduledrepair_parser.add_argument('--incremental', action='store_true',
                                            help='Enable incremental repair')
        scheduledrepair_parser.add_argument('--jobthreads', type=int, required=False, default=1,
                                            help='Number of job threads')
        scheduledrepair_parser.add_argument('--scheduleexpr', type=str, required=False,
                                            help='Cron expression for scheduling the repair')
        scheduledrepair_parser.add_argument('--partitionerrange', action='store_true',
                                            help='Enable partitioner range repair')
        scheduledrepair_parser.add_argument('--parallelism', type=self._normalize_parallelism, required=False,
                                            default="Parallel",
                                            help='Parallelism type: Sequential, Parallel, DC-Aware')
        scheduledrepair_parser.add_argument('--optimisestreams', action='store_true',
                                            help='Enable stream optimization (only for Cassandra 4.1 and above)')
        scheduledrepair_parser.add_argument('--datacenters', type=str, required=False,
                                            help='Comma-separated list of datacenters to repair, if not specified all datacenters are included')
        scheduledrepair_parser.add_argument('--tags', type=str, required=False,
                                            help='Tag for the repair job', default="")
        scheduledrepair_parser.add_argument('--delete', action='store_true',
                                            help='Delete the scheduled repair instead of enabling it')
        scheduledrepair_parser.add_argument('--deleteall', action='store_true',
                                            help='Delete all scheduled repairs')

        paxos_group = scheduledrepair_parser.add_mutually_exclusive_group()
        paxos_group.add_argument('--paxosonly', action='store_true', default=False,
                                 help='Run only Paxos repairs')
        paxos_group.add_argument('--skippaxos', action='store_true', default=False,
                                 help='Skip Paxos repairs')

        dashboard_parser = commands_subparser.add_parser(
            "dashboard",
            help="Manage the AxonOps Dashboards")

        dashboard_parser.set_defaults(func=self.run_dashboard)

        dashboard_parser.add_argument('--list', action='store_true',
                                      help='List all dashboards for the specified cluster')
        file_dash_group = dashboard_parser.add_mutually_exclusive_group()
        file_dash_group.add_argument('--exportpath', type=str, required=False,
                                     help='Path to export dashboards to JSON files')
        file_dash_group.add_argument('--importfile', type=str, required=False,
                                     help='File path to import dashboard from a JSON file')
        dashboard_parser.add_argument('--dashboardname', type=str, required=False,
                                      help='Name of the dashboard to export or delete')
        dashboard_parser.add_argument('--deletedashboard', type=str, required=False,
                                      help='Delete the specified dashboard from AxonOps')
        dashboard_parser.add_argument('--position', type=int, required=False,
                                      help='Position of the dashboard in the list (used for import)')
        dashboard_parser.add_argument('--overwrite', action='store_true',
                                      help='Overwrite existing dashboard when importing')

        silence_parser = commands_subparser.add_parser(
            "silence",
            help="Manage Silences in AxonOps")

        silence_parser.set_defaults(func=self.run_silence)

        silence_parser.add_argument('--list', action='store_true',
                                    help='List all silences for the specified cluster')
        silence_parser.add_argument('--create', action='store_true',
                                    help='Create a new silence')
        silence_parser.add_argument('--deletesilence', type=str, required=False,
                                    help='Delete silences by ID')
        silence_parser.add_argument('--duration', type=str, required=False,
                                    help='Duration of the silence. Integer number followed by one of "s, m, h, d, w, M, y", default 1h',
                                    default="1h")
        silence_parser.add_argument('--cronexpr', type=str, required=False,
                                    help='Cron expression for scheduling the silence')
        silence_parser.add_argument('--dcs', type=json.loads, required=False,
                                    help='Json string representing the datacenters, racks and nodes to silence. Example: {"Name": "fsn1", "Racks": [{"Name": "RAC1", "Nodes": ["b167aca6-b6b1-4bd5-bc45-3e27632e844d"]}]}')
        silence_parser.add_argument('--silencemetricsalerts', action='store_true',
                                    help='Silence Metrics Alerts', default=False)
        silence_parser.add_argument('--silenceservicechecksalerts', action='store_true',
                                    help='Silence Service Checks Alerts', default=False)
        silence_parser.add_argument('--silenceeventalerts', action='store_true',
                                    help='Silence Event Alerts', default=False)
        silence_parser.add_argument('--silencebackupalerts', action='store_true',
                                    help='Silence Backup Alerts', default=False)
        silence_parser.add_argument('--silencebackuprestorealerts', action='store_true',
                                    help='Silence Backup Restore Alerts', default=False)
        silence_parser.add_argument('--silenceauditalerts', action='store_true',
                                    help='Silence Audit Alerts', default=False)
        silence_parser.add_argument('--silenceadaptiverepairalerts', action='store_true',
                                    help='Silence Adaptive Repair Alerts', default=False)
        silence_parser.add_argument('--silencegenericalerts', action='store_true',
                                    help='Silence Generic Alerts', default=False)
        silence_parser.add_argument('--silencegenerictaskalerts', action='store_true',
                                    help='Silence Generic Task Alerts', default=False)
        silence_parser.add_argument('--silencelogalerts', action='store_true',
                                    help='Silence Log Alerts', default=False)
        silence_parser.add_argument('--silencenodealerts', action='store_true',
                                    help='Silence Node Alerts', default=False)
        silence_parser.add_argument('--silencerepairalerts', action='store_true',
                                    help='Silence Repair Alerts', default=False)
        silence_parser.add_argument('--silencerollingrestartalerts', action='store_true',
                                    help='Silence Rolling Restart Alerts', default=False)
        silence_parser.add_argument('--silencescheduledreportsalerts', action='store_true',
                                    help='Silence Scheduled Reports Alerts', default=False)

        alerts_parser = commands_subparser.add_parser(
            "alerts",
            help="Export AxonOps alert rules, routes, and integrations to JSON")

        alerts_parser.set_defaults(func=self.run_alerts)

        alerts_parser.add_argument('--exportpath', type=str, required=True,
                                   help='Directory to write alert rules and integrations '
                                        'JSON files. Created if missing.')
        alerts_parser.add_argument('--include-secrets', action='store_true', default=False,
                                   help='Include integration secrets (webhook URLs, API '
                                        'keys, etc.) in the export instead of redacting. '
                                        'When set, exported filenames are auto-appended '
                                        'to a .gitignore in the export directory.')

        apply_tuned_alerts_parser = commands_subparser.add_parser(
            "apply-tuned-alerts",
            help="POST a tuned alert-rules JSON back to the live AxonOps cluster")

        apply_tuned_alerts_parser.set_defaults(func=self.run_apply_tuned_alerts)

        apply_tuned_alerts_parser.add_argument('--input', type=str, required=True,
                                               help='Path to the tuned alert-rules JSON file')
        apply_tuned_alerts_parser.add_argument('--dry-run', action='store_true', default=False,
                                               help='Print what would be POSTed without making any API calls')
        apply_tuned_alerts_parser.add_argument('--yes', action='store_true', default=False,
                                               help='Skip the interactive confirmation prompt')
        apply_tuned_alerts_parser.add_argument('--continue-on-error', action='store_true', default=False,
                                               help='Continue applying remaining rules after a POST failure '
                                                    '(default: stop on first failure). Exit non-zero if any '
                                                    'rule failed.')
        apply_tuned_alerts_parser.add_argument('--allow-redacted', action='store_true', default=False,
                                               help='Allow applying an input file that contains '
                                                    "'***REDACTED***' values (skipped safety check). Use "
                                                    'only if you understand that the literal sentinel '
                                                    'string will be POSTed to the server.')

        tune_alerts_parser = commands_subparser.add_parser(
            "tune-alerts",
            help="Tune existing alert rule thresholds against the last 7 days of observed metrics")

        tune_alerts_parser.set_defaults(func=self.run_tune_alerts)

        tune_alerts_parser.add_argument('--input', type=str, required=False,
                                        help='Path to alert_rules.json (mutually exclusive with --from-api)')
        tune_alerts_parser.add_argument('--from-api', action='store_true', default=False,
                                        help='Fetch alert rules from the live API instead of --input')
        tune_alerts_parser.add_argument('--output-dir', type=str, default=None,
                                        help='Directory for output files (only valid with --from-api).')
        tune_alerts_parser.add_argument('--profile', type=str, default='default',
                                        choices=['noisy', 'default', 'quiet'],
                                        help='Preset: noisy=p95/5%%-10%%, default=p99/10%%-20%%, quiet=p99.9/20%%-50%%')
        tune_alerts_parser.add_argument('--percentile', type=float, default=None,
                                        help='Override profile percentile (0 < P < 100)')
        tune_alerts_parser.add_argument('--warning-headroom', type=float, default=None,
                                        help='Override profile warning headroom (e.g. 0.10 = +10%%)')
        tune_alerts_parser.add_argument('--critical-headroom', type=float, default=None,
                                        help='Override profile critical headroom (e.g. 0.20 = +20%%)')
        tune_alerts_parser.add_argument('--days', type=int, default=7,
                                        help='Lookback window in days for the baseline query (default 7)')
        tune_alerts_parser.add_argument('--min-samples', type=int, default=100,
                                        help='Skip rules with fewer samples than this (default 100)')
        tune_alerts_parser.add_argument('--max-delta', type=float, default=10.0,
                                        help='Skip rules whose new threshold differs from original by more than this multiple (default 10)')
        tune_alerts_parser.add_argument('--include', action='append', default=[],
                                        help='Include rules matching this glob (repeatable)')
        tune_alerts_parser.add_argument('--exclude', action='append', default=[],
                                        help='Exclude rules matching this glob (repeatable; overrides --include)')
        tune_alerts_parser.add_argument('--rule', action='append', default=[],
                                        help='Tune only this exact rule name (repeatable)')
        tune_alerts_parser.add_argument('--incident', action='append', default=[],
                                        help='YYYY-MM-DD UTC day to exclude from baseline and verify coverage for (repeatable)')
        tune_alerts_parser.add_argument('--policy', type=str, default=None,
                                        help='Path to a JSON policy file with pinned thresholds that override '
                                             'workload-derived tuning for matching rule-name globs. Format: '
                                             '{"pinned_thresholds": [{"pattern": "Disk *", "warning": 70, "critical": 80}]}. '
                                             'Use "extends": "<path>" at the top level to chain a parent policy. '
                                             'When --policy is omitted, the bundled cli/policies/<cluster-type>-defaults.json '
                                             'is loaded automatically.')
        tune_alerts_parser.add_argument('--no-default-policy', action='store_true', default=False,
                                        help='Skip loading the bundled default policy when --policy is omitted. '
                                             'Use to reproduce the pre-bundling behaviour (every catalog rule tuned '
                                             'from observed metrics; no implicit pins).')
        tune_alerts_parser.add_argument('--rewrites', type=str, default=None,
                                        help='Path to a JSON file rewriting rule exprs in-memory before tuning, '
                                             'for clusters whose label schema differs from what the rule expects '
                                             '(e.g. consistency= -> scope=~). The corrected expr is what the tuner '
                                             'queries AND what apply-tuned-alerts writes back. Format: '
                                             '{"expr_rewrites": [{"alert": "<exact name>", "expr": "<new expr>"}]}')
        tune_alerts_parser.add_argument('--set-label', action='append', default=[], dest='set_label',
                                        metavar='[METRIC_GLOB:]LABEL=VALUE',
                                        help='Pin a label selector to a single value in the metric query used to '
                                             'compute thresholds (the stored expr is unchanged). Repeatable. Only '
                                             'rewrites selectors that already reference LABEL; never injects. Prefix '
                                             'with a metric-name glob to confine an overloaded label, e.g. '
                                             "--set-label 'cas_Table_*:scope=mytable'. Use to retarget broken "
                                             "comma-list selectors onto one active keyspace/table, e.g. "
                                             '--set-label keyspace=myks --set-label table=mytable')

        parsed_result: argparse.Namespace = parser.parse_args(args=argv)

        # ensure --tables is only used together with --keyspace
        if getattr(parsed_result, "tables", None) and not getattr(parsed_result, "keyspace", None):
            parser.error("--tables requires --keyspace")

        # ensure --disabled is only used together with tags
        if getattr(parsed_result, "delete", None) and not getattr(parsed_result, "tags", None):
            parser.error("--delete requires --tags")

        # ensure --excludedtables is only used together with --keyspace
        if getattr(parsed_result, "excludedtables", None) and not getattr(parsed_result, "keyspace", None):
            parser.error("--excludedtables requires --keyspace")

        # tune-alerts input source validation
        if getattr(parsed_result, 'func', None) == self.run_tune_alerts:
            has_input = bool(getattr(parsed_result, 'input', None))
            has_from_api = bool(getattr(parsed_result, 'from_api', False))
            if has_input and has_from_api:
                parser.error("--input and --from-api are mutually exclusive")
            if not has_input and not has_from_api:
                parser.error("tune-alerts requires either --input PATH or --from-api")
            if has_from_api and not getattr(parsed_result, 'output_dir', None):
                parser.error("--from-api requires --output-dir")
            if has_input and getattr(parsed_result, 'output_dir', None):
                parser.error("--output-dir is only valid with --from-api")

        # if func() is not present it means that no command was inserted
        if hasattr(parsed_result, 'func'):
            self.run_mandatory_args_check(parsed_result)
            parsed_result.func(parsed_result)
        else:
            parser.print_help()

    def _normalize_parallelism(self, value: str) -> str:
        """ Normalize and validate parallelism input """
        choices = ["Sequential", "Parallel", "DC-Aware"]
        for c in choices:
            if remove_not_alphanumeric(value.lower()) == remove_not_alphanumeric(c.lower()):
                return c
        raise argparse.ArgumentTypeError(f"Invalid parallelism: {value}. Choose one of: {', '.join(choices)}")

    def run_mandatory_args_check(self, args: argparse.Namespace):
        """ Check if mandatory variable are present """
        if not args.org or not args.cluster:
            print("The org and the cluster are mandatory")
            sys.exit(1)
        else:
            if args.v:
                print(f"Org: {args.org}")
                print(f"Cluster: {args.cluster}")

    def run_health(self, args: argparse.Namespace):
        """ Run the health command """
        if args.v:
            print(f"Running health on {args.org}")
            print(args)

        axonops = self.get_axonops(args)

        from .health import Health
        health = Health(axonops, args)
        if not health.print_health():
            sys.exit(1)

    def run_dashboard(self, args: argparse.Namespace):
        """ Run the dashboard management """
        if args.v:
            print(f"Running dashboard management on {args.org}")
            print(args)

        axonops = self.get_axonops(args)

        dashboard = Dashboard(axonops, args)

        dashboard.get_actual_dashboards()
        if args.list:
            dashboard.list_dashboards()
        elif args.exportpath:
            dashboard.export_dashboard(args.exportpath, args.dashboardname)
        elif args.importfile:
            dashboard.import_dashboard(args.importfile, args.dashboardname, args.position, args.overwrite)
        elif args.deletedashboard:
            dashboard.delete_dashboard(args.deletedashboard)
        else:
            print("No action specified for dashboard management.")

    def run_adaptive_repair(self, args: argparse.Namespace):
        """ Run the adaptive repair """
        if args.v:
            print(f"Running repairs on {args.org}")
            print(args)

        # input checking
        if args.enabled and args.disabled:
            print("The option enabled and disabled are mutually exclusive, you can't choose both at the same time.")
            sys.exit(1)

        if not args.enabled and not args.disabled:
            print("At least one option enabled or disabled should be present.")
            sys.exit(1)

        axonops = self.get_axonops(args)

        adaptive_repair = AdaptiveRepair(args, axonops)

        adaptive_repair.get_actual_repair()

        adaptive_repair.check_repair_status()

        adaptive_repair.check_repair_active()

        adaptive_repair.set_options()

        adaptive_repair.set_repair()

    def run_scheduled_repair(self, args: argparse.Namespace):
        """ Run the scheduled repair """
        if args.v:
            print(f"Running scheduled repairs on {args.org}")
            print(args)

        axonops = self.get_axonops(args)

        scheduled_repair = ScheduledRepair(axonops, args)

        if args.deleteall:
            scheduled_repair.remove_all_repairs_from_axonops()
            return

        scheduled_repair.set_options()

        scheduled_repair.set_repair()

    def run_silence(self, args: argparse.Namespace):
        """ Run the silence management """
        if args.v:
            print(f"Running silence management on {args.org}")
            print(args)

        axonops = self.get_axonops(args)

        silence = Silence(axonops, args)

        if args.list:
            silence.list_silences()
        elif args.create:
            silence.create_silence()
        elif args.deletesilence:
            silence.delete_silence(args.deletesilence)
        else:
            print("No action specified for silence management.")

    def run_alerts(self, args: argparse.Namespace):
        """ Run the alerts export """
        if args.v:
            print(f"Running alerts export on {args.org}/{args.cluster}")
            print(_scrubbed_args(args))

        axonops = self.get_axonops(args)

        exporter = AlertsExporter(axonops, args)
        exporter.fetch()
        exporter.export(args.exportpath, include_secrets=args.include_secrets)

    def run_apply_tuned_alerts(self, args: argparse.Namespace):
        """Apply a tuned alert-rules JSON to the live cluster."""
        if args.v:
            print(f"Running apply-tuned-alerts on {args.org}/{args.cluster}")
            print(_scrubbed_args(args))

        from .components.apply_tuned_alerts import AlertsApplier, RedactedInputError

        # Defer AxonOps construction until we've passed the prompt / validation
        # gates below — we don't want a credentialed HTTP session sitting
        # around if the user aborts. Load & validate input first.
        axonops = self.get_axonops(args)
        applier = AlertsApplier(axonops, args)

        try:
            input_json = applier.load_input(args.input)
        except (ValueError, FileNotFoundError, PermissionError) as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(2)

        rules = input_json.get("metricrules", [])
        unexpected = [k for k in input_json.keys() if k not in (
            "name", "metricrules", "eventrules", "logrules", "servicecheckrules",
            "backuprules", "nodeprobes",
        )]
        if unexpected:
            print(
                f"WARNING: input contains unexpected top-level key(s): "
                f"{', '.join(unexpected)} — these will be ignored.",
                file=sys.stderr,
            )

        # Destructive operation: require explicit confirmation unless
        # --yes is set (scripting opt-in) or --dry-run is set (no-op).
        if not args.dry_run and not args.yes:
            if not sys.stdin.isatty():
                print(
                    "ERROR: apply-tuned-alerts is destructive and stdin is not "
                    "a TTY. Pass --yes to confirm non-interactively, or run from "
                    "a terminal.",
                    file=sys.stderr,
                )
                sys.exit(2)
            prompt = (
                f"About to POST {len(rules)} alert rules to "
                f"{args.org}/{args.cluster}. Continue? [y/N] "
            )
            try:
                reply = input(prompt)
            except EOFError:
                reply = ""
            if reply.strip().lower() not in ("y", "yes"):
                print("Aborted.", file=sys.stderr)
                # 130 = "Script terminated by Control-C" convention; signals
                # user-initiated abort to calling shells/scripts.
                sys.exit(130)

        try:
            result = applier.apply(
                input_json,
                dry_run=args.dry_run,
                continue_on_error=args.continue_on_error,
                allow_redacted=args.allow_redacted,
            )
        except RedactedInputError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            sys.exit(2)

        applier.print_summary(result)

        # Exit non-zero if any rule failed (useful signal for CI pipelines).
        if result.failed:
            sys.exit(1)

    def run_tune_alerts(self, args: argparse.Namespace):
        """ Run the alerts tuning """
        if args.v:
            print(f"Running alerts tuning on {args.org}/{args.cluster}")
            print(_scrubbed_args(args))

        axonops = self.get_axonops(args)

        from .components.tune_alerts import TuneAlertsOrchestrator

        config = self._build_tune_alerts_config(args)
        orchestrator = TuneAlertsOrchestrator(axonops, args, config)

        if args.from_api:
            input_json = orchestrator.fetch_from_api()
            # write_output/report use the directory from a synthetic "input path"
            synthetic_input = os.path.join(args.output_dir, "alert_rules.json")
            os.makedirs(args.output_dir, exist_ok=True)
            source_label = synthetic_input
        else:
            input_json = orchestrator.load_input(args.input)
            source_label = args.input

        result = orchestrator.tune_all(input_json)
        json_path = orchestrator.write_output(source_label, result)
        try:
            orchestrator.write_audit_report(source_label, result)
        except OSError as e:
            print(
                f"WARNING: tuned JSON written to {json_path} but audit report write failed: {e}. "
                f"Re-run with the same arguments to regenerate the report.",
                file=sys.stderr,
            )
            orchestrator.print_summary(result, json_path)
            sys.exit(2)
        orchestrator.print_summary(result, json_path)

    @staticmethod
    def _build_tune_alerts_config(args):
        from .components.tune_alerts import TuneAlertsConfig, parse_set_label_arg

        # Profile presets
        presets = {
            'noisy':   (95.0,  0.05, 0.10),
            'default': (99.0,  0.10, 0.20),
            'quiet':   (99.9,  0.20, 0.50),
        }
        p_percentile, p_warn, p_crit = presets[args.profile]

        # Load the policy chain. When the caller passes --policy, that file
        # is the source of truth (it can `extends` the bundled default to
        # keep universal pins). When --policy is omitted, fall back to the
        # bundled cluster-type default so a fresh customer doesn't have 30+
        # "skipped (nonsensical)" outcomes for the catalog's any-gt-0 rules.
        # --no-default-policy opts out entirely.
        pinned_rules = []
        if getattr(args, 'policy', None):
            pinned_rules = Application._load_policy_file(args.policy)
        elif not getattr(args, 'no_default_policy', False):
            cluster_type = getattr(args, 'cluster_type', None) or "cassandra"
            default_path = Application._default_policy_path(cluster_type)
            if default_path is not None:
                pinned_rules = Application._load_policy_file(default_path)
                print(f"Loaded bundled default policy: {default_path}", file=sys.stderr)

        expr_rewrites = {}
        if getattr(args, 'rewrites', None):
            expr_rewrites = Application._load_rewrites_file(args.rewrites)

        set_labels = [parse_set_label_arg(a) for a in (getattr(args, 'set_label', None) or [])]

        return TuneAlertsConfig(
            profile=args.profile,
            percentile=args.percentile if args.percentile is not None else p_percentile,
            warning_headroom=args.warning_headroom if args.warning_headroom is not None else p_warn,
            critical_headroom=args.critical_headroom if args.critical_headroom is not None else p_crit,
            min_samples=args.min_samples,
            max_delta=args.max_delta,
            include=list(args.include or []),
            exclude=list(args.exclude or []),
            rules=list(args.rule or []),
            incidents=list(args.incident or []),
            pinned_rules=pinned_rules,
            expr_rewrites=expr_rewrites,
            set_labels=set_labels,
            days_back=args.days,
        )

    @staticmethod
    def _default_policy_path(cluster_type):
        """Return the path to the bundled default policy for a cluster type,
        or None if none ships for that type. The policies/ directory sits
        alongside the axonopscli package."""
        here = os.path.dirname(os.path.abspath(__file__))
        # cli/axonopscli/ -> cli/policies/
        cli_dir = os.path.dirname(here)
        candidate = os.path.join(cli_dir, "policies", f"{cluster_type}-defaults.json")
        return candidate if os.path.isfile(candidate) else None

    @staticmethod
    def _load_policy_file(path, _seen=None):
        """Load a JSON policy file. Returns the pinned_thresholds list.

        Supports top-level ``"extends": "<path>"`` for policy chaining: the
        parent file is loaded first, then the child's entries overlay it.
        Child entries override parent entries by exact ``pattern`` match;
        new patterns are appended in child order. The extends path is
        resolved relative to the child file's directory.

        Pinned threshold values may be the literal string ``"shipped"`` —
        the pin path resolves this to the rule's current
        ``warningValue``/``criticalValue`` at apply time. Useful for
        documenting "pin at whatever the rule currently has" without
        restating numbers.

        Raises ValueError with a clear message on any shape problem,
        including circular extends chains.
        """
        # Use the canonical path so a chain like A->B->A is caught regardless
        # of how the user wrote the paths (relative vs absolute).
        canonical = os.path.realpath(path)
        if _seen is None:
            _seen = set()
        if canonical in _seen:
            chain = " -> ".join(list(_seen) + [canonical])
            raise ValueError(f"policy file {path!r}: circular extends chain: {chain}")
        _seen = _seen | {canonical}

        with open(path, "r") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError as e:
                raise ValueError(f"policy file {path!r} is not valid JSON: {e}")
        if not isinstance(data, dict):
            raise ValueError(f"policy file {path!r} must be a JSON object at top level")

        # Resolve extends chain first so child overlays come on top.
        parent_pinned = []
        extends_path = data.get("extends")
        if extends_path is not None:
            if not isinstance(extends_path, str):
                raise ValueError(f"policy file {path!r}: extends must be a string path")
            if not os.path.isabs(extends_path):
                extends_path = os.path.join(os.path.dirname(canonical), extends_path)
            parent_pinned = Application._load_policy_file(extends_path, _seen=_seen)

        pinned = data.get("pinned_thresholds", [])
        if not isinstance(pinned, list):
            raise ValueError(f"policy file {path!r}: pinned_thresholds must be a list")
        for i, entry in enumerate(pinned):
            if not isinstance(entry, dict):
                raise ValueError(f"policy file {path!r}: pinned_thresholds[{i}] must be an object")
            for key in ("pattern", "warning", "critical"):
                if key not in entry:
                    raise ValueError(
                        f"policy file {path!r}: pinned_thresholds[{i}] missing required key {key!r}")
            for key in ("warning", "critical"):
                v = entry[key]
                if not isinstance(v, (int, float)) and v != "shipped":
                    raise ValueError(
                        f"policy file {path!r}: pinned_thresholds[{i}].{key} must be a number "
                        f"or the literal string 'shipped' (got {v!r})")

        # Overlay: child entries override parent by exact pattern; new
        # patterns appended after parent entries in child order.
        child_patterns = {e["pattern"] for e in pinned}
        merged = [p for p in parent_pinned if p.get("pattern") not in child_patterns] + pinned
        return merged

    @staticmethod
    def _load_rewrites_file(path):
        """Load a JSON expr-rewrites file. Returns a dict mapping rule
        ``alert`` name to its replacement ``expr`` string.

        Used when the cluster's metric label schema diverges from what the
        shipped rule assumes (e.g. ``consistency='LOCAL_QUORUM'`` when the
        cluster encodes consistency into the ``scope`` label). The rewrites
        apply in-memory at the start of tuning, so the tuner queries the
        correct expr AND apply-tuned-alerts writes the correct expr back.

        Schema:
            {"expr_rewrites": [
                {"alert": "<exact rule name>", "expr": "<new expr>",
                 "_note": "<optional rationale>"}
            ]}
        """
        with open(path, "r") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError as e:
                raise ValueError(f"rewrites file {path!r} is not valid JSON: {e}")
        if not isinstance(data, dict):
            raise ValueError(f"rewrites file {path!r} must be a JSON object at top level")
        entries = data.get("expr_rewrites", [])
        if not isinstance(entries, list):
            raise ValueError(f"rewrites file {path!r}: expr_rewrites must be a list")
        out = {}
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise ValueError(f"rewrites file {path!r}: expr_rewrites[{i}] must be an object")
            for key in ("alert", "expr"):
                if key not in entry:
                    raise ValueError(
                        f"rewrites file {path!r}: expr_rewrites[{i}] missing required key {key!r}")
            alert = entry["alert"]
            if alert in out:
                raise ValueError(
                    f"rewrites file {path!r}: duplicate entry for alert {alert!r}")
            out[alert] = entry["expr"]
        return out
