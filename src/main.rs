fn main() -> anyhow::Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    match args.as_slice() {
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
