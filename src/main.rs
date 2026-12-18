fn main() -> anyhow::Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    match args.as_slice() {
        [cmd, peer] if cmd == "licensed-ready" => {
            let status =
                tokio::runtime::Runtime::new()?.block_on(mk_route::flow::health(peer.parse()?))?;
            anyhow::ensure!(
                status["licensed"] == true && status["grants_ready"] == true,
                "licensed ingress unavailable"
            );
            Ok(())
        }
        [cmd, peer] if cmd == "health" => {
            println!(
                "{}",
                tokio::runtime::Runtime::new()?.block_on(mk_route::flow::health(peer.parse()?))?
            );
            Ok(())
        }
        [cmd] if cmd == "init" => mk_route::flow::init(),
        [cmd, b, d] if cmd == "forward" || cmd == "licensed-forward" => {
            if cmd == "licensed-forward" {
                anyhow::ensure!(
                    std::env::var_os("MK_GRANTS").is_some(),
                    "MK_GRANTS required"
                );
            }
            tokio::runtime::Runtime::new()?.block_on(mk_route::flow::server(b.parse()?, d.parse()?))
        }
        [cmd, b, d, path] if cmd == "adapter" => {
            let (tx, _rx) = std::sync::mpsc::channel();
            tokio::runtime::Runtime::new()?.block_on(mk_route::flow::client(
                b.parse()?,
                d.parse()?,
                path.clone(),
                Default::default(),
                tx,
            ))
        }
        [cmd, addr] if cmd == "echo" => mk_route::serve(addr.parse()?, None),
        [cmd, addr, target] if cmd == "relay" => {
            mk_route::serve(addr.parse()?, Some(target.parse()?))
        }
        [cmd] if cmd == "bench" => {
            println!("{}", mk_route::run()?);
            Ok(())
        }
        _ => anyhow::bail!("echo BIND | relay BIND TARGET | bench"),
    }
}
