CREATE VIRTUAL TABLE article_search USING fts5 (text, tokenize = 'trigram');
