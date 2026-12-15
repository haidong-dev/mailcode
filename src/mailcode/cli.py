"""Unified command-line interface for MailCode."""

from __future__ import annotations

import argparse
import logging
import sys
from typing import List, Optional

from mailcode import __version__
from mailcode.bridge import MailCodeBridge
from mailcode.config import DEFAULT_CONFIG, load_config
from mailcode.providers import create_provider, list_provider_names
from mailcode.sender_cli import run_send
from mailcode.setup_wizard import generate_service_file, run_doctor, run_init_wizard


def _configure_logging(verbose: bool = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mailcode",
        description="Control Claude Code, Codex, OpenCode, Gemini CLI, and any coding agent over email.",
    )
    parser.add_argument("-V", "--version", action="version", version=f"mailcode {__version__}")
    parser.add_argument(
        "-c",
        "--config",
        default=None,
        help="Path to config.json (default: ~/.config/mailcode/config.json or $MAILCODE_CONFIG)",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging")

    sub = parser.add_subparsers(dest="command", required=True)

    # init
    sub.add_parser("init", help="Interactive setup wizard (IMAP/SMTP presets + login test)")

    # run
    p_run = sub.add_parser("run", help="Start the IMAP IDLE daemon")
    p_run.add_argument(
        "--once",
        action="store_true",
        help="Poll INBOX once, finish queued tasks, and exit",
    )

    # send
    p_send = sub.add_parser(
        "send",
        help="Send files or Markdown briefs to yourself (replying seamlessly starts an AI Q&A)",
    )
    p_send.add_argument("files", nargs="*", help="Files to attach (or upload via large_file_hook)")
    p_send.add_argument("-s", "--subject", default="", help="Email subject")
    p_send.add_argument("-b", "--body", default="", help="Markdown body text")
    p_send.add_argument("--body-file", default="", help="Read Markdown body from file")
    p_send.add_argument("--to", default="", help="Recipient email (defaults to first allowed_sender)")
    p_send.add_argument("--provider", default="", help="Bind reply thread to a specific provider")
    p_send.add_argument("--session-id", default="", help="Bind reply thread to an existing session ID")
    p_send.add_argument("--label", default="", help="Header badge label (default: Outbound)")

    # doctor
    sub.add_parser("doctor", help="Verify config, IMAP/IDLE, SMTP, workspace, and installed CLI agents")

    # providers
    sub.add_parser("providers", help="List built-in coding agent providers and local availability")

    # install-service
    p_svc = sub.add_parser(
        "install-service",
        help="Generate a macOS launchd plist or Linux systemd user service",
    )
    p_svc.add_argument(
        "--os",
        choices=["macos", "linux"],
        default=None,
        help="Override detected OS target",
    )
    p_svc.add_argument(
        "--write",
        action="store_true",
        help="Write the service file to its standard user location",
    )

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    _configure_logging(verbose=args.verbose)

    if args.command == "init":
        return run_init_wizard(args.config)

    if args.command == "providers":
        try:
            cfg = load_config(args.config, require_auth=False)
        except FileNotFoundError:
            cfg = DEFAULT_CONFIG
        print(f"{'Provider':<12} {'Status':<10} {'Binary / Detail'}")
        print("-" * 64)
        for name in list_provider_names():
            prov = create_provider(name, cfg)
            ok, detail = prov.is_available()
            print(f"{name:<12} {'available' if ok else 'missing':<10} {detail}")
        return 0

    if args.command == "install-service":
        return generate_service_file(
            config_path=args.config,
            system_override=args.os,
            write_file=args.write,
        )

    try:
        cfg = load_config(args.config, require_auth=True)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.command == "doctor":
        return run_doctor(cfg)

    if args.command == "send":
        return run_send(
            cfg,
            files=args.files,
            subject=args.subject,
            body=args.body,
            body_file=args.body_file,
            to_addr=args.to,
            provider=args.provider,
            session_id=args.session_id,
            model_label=args.label,
        )

    if args.command == "run":
        bridge = MailCodeBridge(cfg)
        return bridge.serve(once=args.once)

    return 1


if __name__ == "__main__":
    sys.exit(main())
