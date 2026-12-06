-- Publish reviewed charts locally, and keep relative research links working.
local repo = 'https://github.com/PipeKnight/family-tree/blob/main/'
local charts = {
  ['population.png'] = true,
  ['1911-ethnography.png'] = true,
  ['1917-surnames.png'] = true,
  ['revision-households.png'] = true,
}
function Link(link)
  local target = link.target
  if target:match('^https?://') or target:match('^#') then
    return link
  end
  if target:match('^/') or target:find(':', 1, true) or target:find('\\', 1, true) then
    return link.content
  end
  local path, tail = target:match('^([^?#]*)(.*)$')
  local parts = {'research'}
  for part in path:gmatch('[^/]+') do
    if part == '..' then
      if #parts == 0 then return link.content end
      table.remove(parts)
    elseif part ~= '.' then
      table.insert(parts, part)
    end
  end
  link.target = repo .. table.concat(parts, '/') .. tail
  return link
end
function Image(image)
  local name = image.src:match('^penza%-kensha%-data/([%w%-]+%.png)$')
  if not name or not charts[name] then
    error('Kensha article image must be a reviewed local chart: ' .. image.src)
  end
  image.src = 'assets/' .. name
  image.attributes.loading = 'lazy'
  return image
end
