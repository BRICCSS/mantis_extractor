//! End-to-end tests for the command-line tool.

use std::process::Command;

#[test]
fn version_flag_prints_core_version() {
    let output = Command::new(env!("CARGO_BIN_EXE_speed-metal-oxide"))
        .arg("--version")
        .output()
        .expect("the CLI binary should run");
    assert!(output.status.success());
    let stdout = String::from_utf8(output.stdout).expect("output should be UTF-8");
    assert_eq!(
        stdout.trim(),
        format!("speed-metal-oxide {}", speed_metal_oxide::VERSION)
    );
}
