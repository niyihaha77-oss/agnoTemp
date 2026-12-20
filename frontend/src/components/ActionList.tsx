interface Props {
  title: string
  items: string[]
}

export function ActionList({ title, items }: Props) {
  return (
    <section className="actions">
      <h4>{title}</h4>
      {items.length === 0 && <p className="muted">原文未列出行动项</p>}
      <ol>
        {items.map((item, index) => <li key={index}>{item}</li>)}
      </ol>
    </section>
  )
}
