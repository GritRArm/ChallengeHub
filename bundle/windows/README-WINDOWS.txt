CHALLENGE HUB FOR WINDOWS (uses WSL2)

1. Copy the WHOLE USB folder to the PC (for example to C:\Temp\ChallengeHub). Do not run it from the stick.
2. Test the PC first (optional): double-click selftest.bat. It says PASS / WARN / FAIL for every point.
3. Install: double-click install.bat. Say Yes to the administrator question.
   - If it says "restart", it restarts the PC and continues after you sign in.
   - It never changes an existing .wslconfig file.
4. At the end it prints the web address for students and the setup code for the first teacher.
Everything is described in README-offline-install.md (one folder up).

Files here:
  install.bat / install.ps1   installer (also repairs and upgrades; data stays)
  selftest.bat / selftest.ps1 checks the PC, WSL2, the sandbox, the port
  uninstall.bat               removes the task, the port forwarding and (if you type DELETE) the data
  chub-wsl.tar                the complete Challenge Hub system (Linux) for WSL2
  wsl.*.msi                   the WSL installer from Microsoft (offline)
