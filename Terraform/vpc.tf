# Reference existing VPC

data "aws_vpc" "main" {
  filter {
    name   = "tag:Name"
    values = ["main-vpc"] # Change to your actual VPC name if different
  }
}

# Reference existing subnets

data "aws_subnet" "public_a" {
  filter {
    name   = "tag:Name"
    values = ["public-subnet-a"]
  }
  vpc_id = data.aws_vpc.main.id
}

data "aws_subnet" "public_b" {
  filter {
    name   = "tag:Name"
    values = ["public-subnet-b"]
  }
  vpc_id = data.aws_vpc.main.id
}

data "aws_subnet" "private_a" {
  filter {
    name   = "tag:Name"
    values = ["private-subnet-a"]
  }
  vpc_id = data.aws_vpc.main.id
}

data "aws_subnet" "private_b" {
  filter {
    name   = "tag:Name"
    values = ["private-subnet-b"]
  }
  vpc_id = data.aws_vpc.main.id
}

# Reference existing Internet Gateway

data "aws_internet_gateway" "gw" {
  filter {
    name   = "attachment.vpc-id"
    values = [data.aws_vpc.main.id]
  }
}

# Reference existing NAT Gateway

data "aws_nat_gateway" "main" {
  id = "nat-0df5dd287ea73822e" # Replace with your NAT Gateway ID
}

# Reference existing public route table
data "aws_route_table" "public" {
  route_table_id = "rtb-090f41c8d386a5d67" # Replace with your public route table ID
}

# Reference existing private route table for AZ-a
data "aws_route_table" "private_a" {
  route_table_id = "rtb-0ec1f33d1cd69d73c" # Replace with your private-a route table ID
}

# Reference existing private route table for AZ-b
data "aws_route_table" "private_b" {
  route_table_id = "rtb-0f978c577097c19fd" # Replace with your private-b route table ID
}


