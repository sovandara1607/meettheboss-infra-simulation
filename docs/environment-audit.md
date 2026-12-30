# Local audit, 30 December 2026

The connected workspace was empty and outside Git. This new child directory is the whole project. The supplied Fedora 44 and fish description differs from the connected Mac. Only macOS was available to execute tests.

- macOS 27.3.1, zsh, arm64, 10 physical and logical cores, Hypervisor supported, 16 GiB RAM, memory_pressure reported 40% free, zero swap used, 112 GiB disk available.
- Started already installed Docker Desktop 29.9.3 (desktop-linux Unix socket). VM reports 10 CPUs and 6,209,712,128 bytes. Four exited LeCraft containers, two volumes, networks bridge, host, none and lecraft_default existed. No running containers. No lab resources. Leave those resources alone.
- kubectl 1.36.1 with only orbstack (current), Go 1.26.5, Node 26.10.0, npm 11.19.1, k6 2.2.0, Python 3.14.7, PostgreSQL client 18.4, Chrome and Playwright present. No Podman, Helm, k3d or fish in PATH. Install k3d under .lab. Helm CLI is optional.
- TCP listeners visible without elevation included 3773, 5000, 7000, 7768, 9222, 11434, 44950, 44960, 51180, 54214, 57621, 59869. Reserve loopback 18080 for Traefik and 16443 for Kubernetes. Dynamic ports may change.
- SELinux and firewalld do not apply. macOS application firewall already disabled, packet filter query denied to this user. No privilege escalation or firewall changes. Local HTTP only. Keep synthetic data and do not publish ports to LAN.
- Watch Docker memory pressure, registry availability, CPU throttling and competing desktop apps. A dedicated kubeconfig avoids switching the global context. A Linux host needs existing access to a local Docker engine that supports k3d node containers. Do not relax host security policies.

## After deployment

All three K3s nodes fit in the Docker VM. Docker reported about 2 GiB across the local lab containers in one observation during the neighbor run. Node readings can overlap. Do not sum Kubernetes node capacity to estimate physical RAM. Image downloads, the Go cache and Docker build layers reduced free host disk to about 92 GiB during this session. Plan additional space for repeated raw exports. The active host context remained orbstack. The k3d context exists only in the ignored lab kubeconfig.
