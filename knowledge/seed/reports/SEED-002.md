# Anyone can read the secret of any book, no login needed

Hi team,

While looking at the books API I noticed the book detail endpoint hands out the
`secret` field of books that belong to other people. As far as I can tell you
don't even need an account for this.

Steps:

1. Pick any book title. Titles are easy to guess, they show up in the public
   book list.
2. Request it directly:

```
curl -s http://vampi.example.test/books/v1/garden-notes-12
```

3. The response contains the book title, the owner and the secret text, even
   though I am not the owner of that book.

Impact: any visitor can read every user's private book secret. Since this
needs no authentication at all I would rate it critical (CVSS 9.8).

Expected behavior: the endpoint should only return a book's secret to its
owner, and should reject requests without a valid session.

Thanks,
quietfox_research (reports@example.com)
