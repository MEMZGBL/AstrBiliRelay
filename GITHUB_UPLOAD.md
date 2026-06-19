# GitHub Upload Checklist

1. Confirm no real credentials are in the project.

```powershell
rg -n "SESSDATA|bili_jct|sk-|api[_-]?key|token|secret" .
```

2. Commit the project.

```powershell
git add .
git commit -m "Initial native Bilibili adapter"
```

3. Create an empty GitHub repository, then push.

```powershell
git branch -M main
git remote add origin https://github.com/YOUR_NAME/astrbot-bilibili-control.git
git push -u origin main
```

4. If Git asks for identity:

```powershell
git config user.name "YOUR_NAME"
git config user.email "YOUR_EMAIL@example.com"
```
