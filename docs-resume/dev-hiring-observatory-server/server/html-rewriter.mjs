import { parse } from 'parse5';

function* descendants(node) {
  for (const child of node.childNodes ?? []) {
    yield child;
    yield* descendants(child);
  }
}

// Implements the anchor and text callbacks used by the listing crawler.
export class ListingRewriter {
  on(selector, handler) {
    if (selector !== 'a[href]') throw new Error('Unsupported listing selector');
    this.handler = handler;
    return this;
  }

  transform(response) {
    return {
      arrayBuffer: async () => {
        const content = await response.arrayBuffer();
        const document = parse(new TextDecoder().decode(content));
        for (const node of descendants(document)) {
          if (node.tagName !== 'a' || !node.attrs.some(attr => attr.name === 'href')) continue;
          let end;
          this.handler.element({
            getAttribute: name => node.attrs.find(attr => attr.name === name)?.value ?? null,
            onEndTag: callback => { end = callback; },
          });
          for (const child of descendants(node)) {
            if (child.nodeName === '#text') this.handler.text({ text: child.value });
          }
          end?.();
        }
        return content;
      },
    };
  }
}
