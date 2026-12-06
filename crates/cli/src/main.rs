//! Command-line tool for Speed Metal Oxide.
//!
//! Subcommands are added in later milestones (see docs/plan.md). For now the
//! tool only reports its version.

use clap::Parser;

/// Fast concept extraction from text.
#[derive(Parser, Debug)]
#[command(name = "speed-metal-oxide", version = speed_metal_oxide::VERSION, about)]
struct Cli {}

fn main() {
    let _cli = Cli::parse();
    println!("speed-metal-oxide {}", speed_metal_oxide::VERSION);
}
