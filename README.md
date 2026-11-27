# retained-media

Media and publishing queue for [@retained.archives](https://www.instagram.com/retained.archives/).

- `posts/<id>/` holds the slides, videos and `post.json` for one post.
- `.github/workflows/publish.yml` checks every 15 minutes and publishes posts that are approved and due, through the official Instagram Graph API.
- Nothing is published unless `post.json` says `"approved": true`.
- Credentials live only in the repository secrets `IG_TOKEN` and `IG_USER_ID`.
