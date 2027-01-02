//! Unix process test for the shutdown hook used by both HTTP services.
use std::io::{self, BufRead, BufReader, Read, Write};
use std::net::TcpStream;
use std::process::{Child, Command, Stdio};
use std::sync::mpsc::{self, Receiver};
use std::thread;
use std::time::Duration;

use axum::{Router, routing::get};
use tokio::net::TcpListener;

const TIMEOUT: Duration = Duration::from_secs(15);

struct ChildServer(Child);

impl Drop for ChildServer {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

fn wait_for_line(output: &Receiver<String>, marker: &str) -> String {
    loop {
        let line = output
            .recv_timeout(TIMEOUT)
            .unwrap_or_else(|error| panic!("server did not report {marker:?}: {error}"));
        if let Some((_, value)) = line.split_once(marker) {
            return value.to_owned();
        }
    }
}

#[test]
fn drains_requests_on_sigterm_and_ctrl_c() {
    for signal in ["TERM", "INT"] {
        let mut server = ChildServer(
            Command::new(std::env::current_exe().unwrap())
                .args([
                    "--exact",
                    "graceful_shutdown_test::serve_held_request",
                    "--nocapture",
                    "--ignored",
                ])
                .env("AIKYA_SHUTDOWN_TEST_CHILD", "1")
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .spawn()
                .unwrap(),
        );
        let stdout = server.0.stdout.take().unwrap();
        let (tx, rx) = mpsc::channel();
        thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if tx.send(line).is_err() {
                    break;
                }
            }
        });

        let address = wait_for_line(&rx, "listening on ").parse().unwrap();
        let mut request = TcpStream::connect_timeout(&address, TIMEOUT).unwrap();
        request.set_read_timeout(Some(TIMEOUT)).unwrap();
        request
            .write_all(b"GET /slow HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n")
            .unwrap();
        wait_for_line(&rx, "request started");

        let signalled = Command::new("kill")
            .args(["-s", signal, &server.0.id().to_string()])
            .status()
            .unwrap();
        assert!(signalled.success(), "could not send SIG{signal}");
        wait_for_line(&rx, "shutdown received");

        server
            .0
            .stdin
            .take()
            .unwrap()
            .write_all(b"finish\n")
            .unwrap();
        let mut response = String::new();
        request.read_to_string(&mut response).unwrap();
        assert!(response.starts_with("HTTP/1.1 200 OK\r\n"), "{response}");
        assert!(response.ends_with("request finished"), "{response}");
        wait_for_line(&rx, "server drained");
        assert!(
            server.0.wait().unwrap().success(),
            "SIG{signal} exit failed"
        );
    }
}

#[tokio::test]
#[ignore = "runs as the child process in the shutdown test"]
async fn serve_held_request() {
    if std::env::var_os("AIKYA_SHUTDOWN_TEST_CHILD").is_none() {
        return;
    }

    let listener = TcpListener::bind("127.0.0.1:0").await.unwrap();
    let shutdown = super::shutdown_signal().unwrap();
    println!("listening on {}", listener.local_addr().unwrap());

    let app = Router::new().route(
        "/slow",
        get(|| async {
            println!("request started");
            // Keep the request alive until the parent observes the shutdown hook.
            tokio::task::spawn_blocking(|| {
                let mut release = String::new();
                assert_ne!(io::stdin().read_line(&mut release).unwrap(), 0);
            })
            .await
            .unwrap();
            "request finished"
        }),
    );
    axum::serve(listener, app)
        .with_graceful_shutdown(async {
            shutdown.await;
            println!("shutdown received");
        })
        .await
        .unwrap();
    println!("server drained");
}
